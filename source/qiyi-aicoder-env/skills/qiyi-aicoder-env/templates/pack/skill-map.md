# 第三方 skill 映射表（研发阶段 → 官方/三方 skill；确无才自建 qiyi-）

| 阶段 | skill | 来源 |
|---|---|---|
| 调研 | bmad-domain/market/technical-research | BMAD |
| PRD | bmad-create-prd / product-brief / validate-prd | BMAD |
| 架构 | bmad-create-architecture | BMAD |
| Epic 拆 Story | bmad-create-epics-and-stories / create-story / sprint-planning | BMAD |
| 开发+单元+mock 集成 | bmad-dev-story + **superpowers:test-driven-development** + python-testing（或对应语言） | BMAD+Superpowers |
| 真集成+真 e2e | bmad-qa-generate-e2e-tests + ai-regression-testing + e2e-testing | BMAD+已有 |
| Code Review ×3 | bmad-code-review + bmad-review-adversarial-general + bmad-review-edge-case-hunter | BMAD |
| Ship 门禁 | superpowers:verification-before-completion + qiyi-ship-gate.py | Superpowers+hook |
| 复盘 | bmad-retrospective + memory-review | BMAD+已有 |

确无官方/三方可用时才自建 skill（`qiyi-` 前缀，项目级放宽方法论 §8）。
开发阶段 TDD 纪律权威源＝superpowers:test-driven-development；bmad-dev-story 仅 story 骨架。
