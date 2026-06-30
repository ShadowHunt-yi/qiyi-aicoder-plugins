---
name: qiyi-aicoder-env
description: 环境管家——在任意代码项目里建立/检查/修复 AI 编程工作环境（CLAUDE.md 场景分流铁律、rfc-approved.ini gate、契约·flag·UAT 模板、第三方 skill 映射、门禁 hook）并备齐 9 个 agent，环境就绪后交棒主 agent 做流程编排。当用户说「建立/检查/修复编程环境」「/qiyi-aicoder-env」，或进入一个代码项目要做设计/开发/上线时触发。本 skill 只管环境，不做流程编排。
---

# qiyi-aicoder-env — 环境管家

## 0. 调用前置（自愈入口）

**skill 被调用时先跑 selftest + auto-fix（每次调用都跑，幂等）。** 杜绝"装上 plugin 但备件未落位、用户首次调就掉进缺件态"。

入口命令（auto-heal 等价「check + 缺则装」，幂等无副作用）：

```bash
python3 checks/qiyi_env_check.py --mode auto-heal --project-root <proj>
```

幂等约束：auto-heal 对 pack（通用规则 + 项目模板）/ CLAUDE.md §3 段做 **SHA-256 内容指纹收敛**——落位文件字节摘要 != plugin 源则覆盖到 == 源，已 == 源则跳过不写盘（幂等）；源不可读则 fail-safe 不覆盖。agent 走 plugin 原生 `agents/`，不在内容指纹收敛列。装/修 agent 后输出 `restart_required=true` → 须重启 Claude Code 方可识别新 agent。

**环境产物体检自愈**：auto-heal 对**全环境产物**（agent + memory + CLAUDE.md 规则段 + 通用规则 + 项目模板）扫**四病症**对症处置——
- **漂移**（副本字节≠源）→ SHA-256 收敛到 == 源
- **废弃残留**（源已删、旧副本还在）→ 按 denylist 精确删
- **冗余**（同一份多处副本）→ 收敛到单一权威源
- **堆积**（plugin cache 旧版本 + 残留 worktree）→ 清理

check 只扫不改，repair/auto-heal 才动手。开发仓与业务项目分流（靠 `DEV-REPO-MARKER.md` 哨兵识别）。

## 1. 定位

本 skill 是**环境管家**：建立 / 检查 / 修复编程工作环境 + 备齐 9 个 agent，环境就绪后**交棒主 agent（Orchestrator）做流程编排**。**本 skill 不做流程编排**。

## 2. 触发后做什么

### 2.1 显式调用 `/qiyi-aicoder-env` — 环境操作菜单

| 选项 | 执行命令 | 之后 |
|---|---|---|
| 1 建立/初始化环境 | `python3 checks/qiyi_env_check.py --mode establish --project-root <proj>` | 就绪 → 交棒主 agent |
| 2 检查环境 | `python3 checks/qiyi_env_check.py --mode check --project-root <proj>` | 报告 |
| 3 修复环境 | `python3 checks/qiyi_env_check.py --mode repair --project-root <proj>` | 修好 → 复检 → 交棒 |
| 4 查状态 | `--mode check` 只读结果 | 状态报告 |
| 0 自愈入口 | `python3 checks/qiyi_env_check.py --mode auto-heal --project-root <proj>` | 自愈 → 交棒 |

> 装/修 agent 后须重启 Claude Code 方可识别新 agent。

### 2.2 自动触发

进入一个代码项目要做设计/开发/上线时：环境装过 → 自检（健康则交棒，不健康转修复）；没装过 → 自动跑选项 1 建环境 → 交棒。

## 3. 环境检查与修复

调 `checks/qiyi_env_check.py`，覆盖三项：

1. **CLAUDE.md**：全局场景分流铁律 + 项目 §3 研发流程在位 → 缺则按 `templates/claude-md-block.md` 补段
2. **Agent**：9 个 agent 在 plugin 原生 `agents/` 在位 → 缺则报明细
3. **提示词/hook**：门禁 hook 存在且可用 → 缺则装精简版

修复原则：能修自动修，不可修**停报用户，不静默吞**。

**环境产物体检**：除上述三项基础检查，check/repair 还对全环境产物扫四病症（漂移/废弃残留/冗余/堆积）对症自愈。

**目录健康分级清理**：四种健康状态分类（✅ 正常 / 📦 散落待收编 / ⚠️ 过时可清 / ❌ 不该存在）。

## 4. 备齐的 agent（除 Orchestrator 全自建）

agent 走 **plugin 级原生**：直挂 **plugin 根 `agents/`**（与 `skills/` 平级），Claude Code 把 plugin 自带 agent 当虚拟 agent 跟随版本加载。除 Orchestrator（主会话本身）外全部以 subagent_type 载入：

- qiyi-planner / qiyi-deployer / qiyi-generator / qiyi-evaluator / qiyi-reviewer-codereview / qiyi-reviewer-adversarial / qiyi-reviewer-edgecase / qiyi-planner-reviewer

**Planner 产出双层评估关**：主 agent 在 Planner 产出后跑两层评估——
- **机制层** `templates/ship-gate/qiyi-planner-check.py`（6 项静态校验，任一 fail → BLOCK）
- **语义层** `qiyi-planner-reviewer`（独立 subagent，5 维度评 [拆分粒度 / AC 可测性 / 依赖顺序 / 一致性 / 漏 Story]）

机制层 pass 才 dispatch 语义层（省 token）。

## 5. 通用规则 + 项目模板（装到目标项目）

物理源 `templates/pack/`（通用规则 + 项目模板），按用途分两组：
- **通用规则 / 模板**（全项目相同，随 skill 分发）：场景分流铁律段 / 第三方 skill 映射表 / RFC 起草薄模板 / 工件目录协议 / 轻量复盘模板
- **项目模板**（每项目不同，项目实例化）：契约 / flag / UAT 模板 / `rfc-approved.ini` 模板 / 标准文档格式（`standard-docs.md`：BRD/PRD/SRS/UC/US/Spec/ADR）/ 体系结构（`architecture-patterns.md`：单体/微服务/事件驱动/CQRS）/ API 设计（`api-design.md`：RESTful/GraphQL/gRPC）/ 数据库设计（`database-design.md`：表设计/索引/分库分表/缓存）/ 安全架构（`security-architecture.md`：认证鉴权/脱敏/密钥/审计）

门禁 hook 源 = `templates/ship-gate/qiyi-ship-gate.py`（随 skill 分发，auto-heal 装到 `~/.claude/scripts/qiyi-ship-gate.py`）。

**文件后缀命名约定**：模板与运行时工件文件名的类型后缀放最末段——模板 = `contract.tmpl.yaml` / `flag.tmpl.yaml` / `rfc-approved.tmpl.ini` / `uat.tmpl.md` / `global.tmpl.yaml`。

## 5.1 用户登记

首次 `establish`/`auto-heal` 时，若全局 `~/.claude/qiyi-aicoder-env/global.yaml` 缺身份，SKILL 询问用户身份字段并写全局（一处登记、所有项目复用）。

| 字段 | 说明 | 示例 |
|---|---|---|
| `display_name` | 用户称呼 | `张三` / `Alice` |
| `feishu_open_id` | 飞书 IM 推送目标 open_id（可选） | `ou_xxxx` |
| `preferred_channel` | 通道偏好（默认 `feishu_im`） | `feishu_im` |
| `registered_at` | 登记时间戳（ISO8601，自动写入） | `2026-05-27T10:00:00+08:00` |

**解析优先级**：项目级 `.qiyi/user.yaml` 有某字段就用项目级，缺则回落全局 `global.yaml`。

## 5.2 dev/ 开发治理收敛

**两层根区分**：

| 层 | 路径 | 装什么 |
|---|---|---|
| **plugin 根** = `project_root` | `source/qiyi-aicoder-env/` | `.claude-plugin/` + `skills/`（成品）+ **`dev/`**（开发治理）|
| **code-root** = 成品根 | `skills/qiyi-aicoder-env/` | `SKILL.md` / `checks/` / `selftest.py` / `templates/` |

**per-sprint 子文件夹隔离**：每个 sprint 一个自包含子文件夹 `dev/{sprint}/`，内含 `contract.yaml` / `stories.yaml` / `sprint-status.yaml` / `docs/` / `uat/` / `subagent-share/{story}/<agent>/`。

## 6. 交棒

环境就绪后，本 skill 退出，控制权交主 agent（Orchestrator）。Orchestrator 自驱：S1/S2/S3 分流 → 规划 → 开发 → 验证 → 评审 → 上线 → 复盘。本 skill **不参与**这些。

## 7. 自检

`python3 selftest.py` 校验 skill 结构完整（SKILL.md / agent 模板 / pack 通用规则 + 项目模板 / qiyi-ship-gate.py 可 --print-prompt）。只校验不实跑产生真实产物。

