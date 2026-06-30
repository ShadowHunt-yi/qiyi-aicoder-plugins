# 工件目录协议（artifact-layout · 单一正本 · D8=A）

> 本文件 = 工件落位 / 隔离协议的**唯一权威源**（D8=A·DR9=A·rfc.tmpl.md 等只引用不复制）。
> 基于真实代码核实（`qiyi-ship-gate.py` `DEFAULT_ARTIFACT_ROOT` 默认 `dev`·D9=D 后
>   Orchestrator 传 `dev/{W}` / generator evidence / reviewer json 路径）。下为目标态。
> per-W 子文件夹隔离（D9=D）：每个 W 一个自包含 `dev/{W}/` 子文件夹·历史 W 留底不被覆盖。
>
> **历史 W 不回迁铁律（P4·呼应 §1.5.2 留底）**：per-W 隔离从 **W25** 起生效；**历史 W（≤W24）
> 已扁平落在 `dev/` 顶层（如 `dev/docs/W24-*.md` 等旧布局）·一律保持扁平原样·⛔ 不回迁进
> `dev/{W}/` 子文件夹**。理由：历史 W 已 ship 且 git/复盘/changelog 引用其旧路径·回迁会断历史
> 引用链且无收益（per-W 隔离只对新 W 防覆盖有价值·旧 W 已不再被新开发覆盖）。即「立 per-W
> 新规·只约束新 W·不溯及既往」——避免「描述了一个不存在目录（把扁平历史描述成 per-W）」的文档债。

## 1. 场景 A — 开发仓（自举）目录树

```plaintext
<plugin根>/                              # = project_root（共享区·项目根）
├── DEV-REPO-MARKER.md / CLAUDE.md       # 项目级固定资产·全局唯一
├── rfc-approved.ini                     # RFC 通过 gate 标记·**项目根**（W27-S5 新名·
│                                        #   兼容期双认旧名 .rfc-approved·单 Story 周期 ship 后删）
├── .claude/agents/qiyi-*.md              # 项目级 agent（stage=dev）
├── agents/qiyi-*.md                      # plugin 原生 agent（使用态加载位）
├── dev/                                 # artifact 根（DEFAULT_ARTIFACT_ROOT）
│   ├── W27/                             # ← 每个 W 一个自包含子文件夹（artifact_root=dev/W27）
│   │   ├── contract.yaml / stories.yaml / sprint-status.yaml / planner-done.ini
│   │   ├── planner-review/              #   双层评估档案（语义层 {W}-planner-{date}.md +
│   │   │                                #   机制层 planner-check-{date}.txt 同目录）
│   │   ├── docs/W27-RFC-v*.md / docs/W27-retro.md / docs/ship-record.md / uat/{story}.md
│   │   └── subagent-share/{story}/{generator,evaluator,reviewer}/
│   ├── W26/ W25/                        # per-W 历史（≥W25）自包含留底·不被新 W 覆盖
│   ├── （W24 及更早）                    # 历史 W（≤W24）扁平留底·不回迁（P4·per-W 仅约束新 W）
└── skills/qiyi-aicoder-env/              # 共享区·code-root（成品代码 + tests/{story}/）
```

## 2. 场景 B — 业务项目目录树

```plaintext
<业务项目根>/                            # = project_root（共享区）
├── CLAUDE.md / .qiyi/user.yaml          # ❌ 无 .qiyi/pack（P25 退役·读 plugin 正本 templates/pack/）
├── rfc-approved.ini                     # RFC 通过 gate 标记·**项目根**（W27-S5 新名·双认旧名 .rfc-approved）
├── dev/{W}/                             # 每个 W 自包含子文件夹（结构同开发仓）
│   ├── contract.yaml / stories.yaml / sprint-status.yaml / planner-done.ini
│   ├── planner-review/ · docs/{W}-RFC-v*.md / docs/{W}-retro.md / docs/ship-record.md / uat/{story}.md
│   └── subagent-share/{story}/{generator,evaluator,reviewer}/
└── (业务代码根：src/ + tests/{story}/ ← 共享区)
   # agent 走 plugin 原生 agents/（不装项目级 .claude/agents/）
   # 模板读 <plugin安装位>/templates/pack/ 正本·业务项目不装 .qiyi/pack 副本（P25·DR1 清存量）
```

## 3. 六 agent 完整 IO 表

> 生成 + 使用 · 含文件名 + 路径（{W}=如 W25 / {story}=如 W25-S1）。

| Agent | 动作 | 文件 / 产物 | 完整路径 |
|---|---|---|---|
| **Planner** | 读 | 评审通过的飞书 RFC | 飞书 SoT |
| Planner | 读 | 模板正本 | code-root `templates/pack/{rfc.tmpl.md, contract.tmpl.yaml, uat.tmpl.md}` |
| Planner | 写 | Story 清单 / 契约 / 迭代状态 | `dev/{W}/{stories.yaml, contract.yaml, sprint-status.yaml}` |
| Planner | 写 | UAT 骨架 | `dev/{W}/uat/{story}.md` |
| **Generator** | 读 | 契约 + Story | `dev/{W}/contract.yaml` `dev/{W}/stories.yaml` |
| Generator | 读 | 现有成品代码 | code-root `skills/qiyi-aicoder-env/**` |
| Generator | 写 | 生产代码 | code-root（成品·共享区） |
| Generator | 写 | 测试代码 | code-root `skills/qiyi-aicoder-env/tests/{story}/`（共享区·长期回归） |
| Generator | 写 | TDD flag×3 | `dev/{W}/subagent-share/{story}/generator/{dev-done.yaml, unit-pass.yaml, mock-integration-pass.yaml}`（D17=A 新名·gate 兼容旧名） |
| Generator | 写 | 业务证据（≥3 件） | `dev/{W}/subagent-share/{story}/generator/evidence/*.txt` |
| **Evaluator** | 读 | 契约/flag+证据/测试/reviewer json | `dev/{W}/contract.yaml` · `dev/{W}/subagent-share/{story}/generator/` · code-root `tests/{story}/` · `dev/{W}/subagent-share/{story}/reviewer/*.json` |
| Evaluator | 写 | 门禁裁定 + 验证证据 | `dev/{W}/subagent-share/{story}/evaluator/verdict.md` + `…/evaluator/evidence/{gate_output.json, probe_*}` |
| **Reviewer 三路** | 读 | worktree diff + 契约 | git worktree · `dev/{W}/contract.yaml` |
| Reviewer 三路 | 写 | 三路评审 json | `dev/{W}/subagent-share/{story}/reviewer/{codereview, adversarial, edgecase}.json` |
| **Orchestrator** | 读 | 飞书 RFC + 各 agent 产物 + 门禁结论 | 飞书 SoT · `dev/{W}/**` |
| Orchestrator | 写 | RFC 通过标记 / RFC 镜像 | **项目根** `rfc-approved.ini`（W27-S5 新名·兼容期双认旧名 `.rfc-approved`·ship 后删） · `dev/{W}/docs/{W}-RFC-v*.md` |
| Orchestrator | 写 | 双层评估汇总 + triage 记录 | `dev/{W}/planner-done.ini`（W27-S5 去点新名·旧名 `.planner-done` 双认） |
| Orchestrator | 写 | 批次 diff（批次评审素材） | `dev/{W}/subagent-share/{W}-batch{n}-skills.diff`（W26 实践·批内 Generator 完成后生成给 Reviewer 读） |
| Orchestrator | 写 | 复盘 | `dev/{W}/docs/{W}-retro.md`（retro.tmpl.md 5 节·W25-D15） |
| Orchestrator | 写 | 项目状态 | code-root `CLAUDE.md`（共享区） |
| **Planner 评估·语义层** | 写 | 规划评审档案 | `dev/{W}/planner-review/{W}-planner-{date}.md`（W27-S5 去点目录） |
| Planner 评估·机制层 | 写 | qiyi-planner-check 结果落盘 | `dev/{W}/planner-review/planner-check-{date}.txt`（与语义层同目录·stdout 同源可追溯） |
| **Deployer** | 读 | 门禁 approved + 全产物 | `dev/{W}/**` |
| Deployer | 写 | commit + tag + push | git |
| Deployer | 写 | ship 记录 | `dev/{W}/docs/ship-record.md`（commit/tag/版本/push 记录/手册 diff URL/门禁终态指针·W27-S5 DP5·D4 验收物化） |
| Deployer | 写 | 用户手册 | code-root `SKILL.md` + 飞书手册（共享区·D4） |

## 4. per-W 子文件夹 vs 共享区 分界

**临时产物进 `dev/{W}/`**：本 W 开发临时产物（contract / stories / subagent-share）按 per-W 隔离。
**最终资产留共享区**：最终合并进产品的资产（成品代码 + `tests/{story}/` + 项目级配置）留 code-root。

⚠️ 唯一例外：`tests/{story}/` 虽按 story 命名但属测试代码、**留 code-root**；门禁 check_c 读
  code-root `tests/{story}/`，其余 check_a/b/d 读 `dev/{W}/`（artifact_root 传 `dev/{W}`）。

> per-W check/repair 不对称声明（封质疑·呼应 check/repair 判据同步教训）：per-W 子文件夹
> （`dev/{W}/`）是开发期临时产物·**heal-on-demand** 建（run_repair 步骤 5b 读项目根
> `rfc-approved.ini`——兼容期双认旧名 `.rfc-approved`——STORY= → 建 `dev/{W}/` 骨架）。它**不进 `--mode check` 体检是有意为之**（非 check/repair 判据
> 遗漏）：per-W 随 W 生灭、按需补建即可，无需常态体检；故只 heal、不 check，二者刻意不对称。

## 5. 工件来源区分（场景 A 手写 / 场景 B heal 派生·P18）

> 协议原只列「工件落在哪」、没区分「工件由谁产生」。同一份目录树·两种来源·处置纪律不同（直接
> 决定「N5 目录清理」「DR11 开发仓豁免」哪些目录碰得、哪些绝不碰）。

| 工件 | 场景 A（开发仓·自举）来源 | 场景 B（业务项目）来源 |
|---|---|---|
| 项目级 `CLAUDE.md` / `DEV-REPO-MARKER.md` | **手写**（手写工作副本·`heal_self_repo` §3 豁免不收敛·DR11 改检查暴露+给建议·绝不自动改） | heal 派生（封条块 `converge_claude_md_section` 收敛到==源·块外用户内容保留） |
| `dev/{W}/contract.yaml` / `stories.yaml` / `uat/` / RFC 镜像 / 复盘 | **手写**（Planner / Orchestrator 手写真产物·heal 只**建空骨架**·绝不写内容·绝不碰已有真产物） | 同左（手写真产物·heal 只建空骨架） |
| `dev/{W}/subagent-share/{story}/` 骨架目录 | heal 派生（`run_repair` 步骤 5b `repair_per_w_skeleton` 按项目根 `rfc-approved.ini`（双认旧名）STORY= 建空骨架·只接 `run_repair`） | heal 派生（同左） |
| `tests/{story}/` + 成品代码 | **手写**（Generator 手写·成品·留 code-root） | 同左（手写成品） |
| 模板正本 `templates/pack/*` | **手写**（开发仓本就有源·改只改源） | ❌ 不在业务项目（读 plugin 正本·P25 不装副本） |
| `.qiyi/pack/` 副本 | ❌ 无（开发仓有源·`check_pack`/`repair_pack` exempt） | ❌ 退役（P25·DR1 heal 主动清存量·读 plugin 正本） |

**来源区分的处置铁律**：
- **手写来源**（项目级 CLAUDE.md / dev/{W} 内 contract/stories/uat/复盘 / 成品代码 / 模板源）：
  skill **绝不自动改手写文件**（守红线·DR11）——开发仓豁免项改「检查暴露现状 + 给自愈建议 ·
  用户手工确认后才动」；N5 目录清理对 `dev/{W}/` 真产物**绝不碰**（铁律）。
- **heal 派生来源**（subagent-share 空骨架 / 业务项目封条块）：随 `run_repair` 按需建/收敛·幂等·
  可自动处置（建空骨架不写内容·封条块覆盖收敛块内·块外保留）。
- 安全边界（N5）：业务项目只清 qiyi-aicoder-env 建的目录（如 `.qiyi/pack` 退役存量）·**绝不碰业务自有
  `src/`**；开发仓 `dev/{W}/` 手写真产物**绝不碰**·只清明确过时空壳（`dev/staging`/`dev/rfc-preview`）。

## 6. 交付物可见性统一原则（W27-S5 · 协议条款）

> RFC §1.7 盘点统一（DR7=A + DR8=A）。本节 = 全 agent 交付物「落盘 + 可见」的协议正本——
> 新增 agent 工件 / 新机制输出一律按本条款命名落位。

1. **一律落盘**：agent 交付物（评审报告 / 评估裁定 / 校验结果 / ship 记录等）一律落盘成文件，
   ⛔ 不允许只存在于 stdout / 对话上下文（凭证可追溯·复盘和审计直接读文件）。机制类 console
   输出照旧 + 同步落盘（如 qiyi-planner-check 落 `planner-review/planner-check-{date}.txt`）。
2. **不带点前缀**：交付物的文件夹与文件名一律**不带点前缀**（Mac Finder / Obsidian / IDE 默认
   可见）。现行新名：`planner-done.ini`（dev/{W}/ 下·双层评估汇总+triage 记录）/
   `planner-review/`（语义层评审 + 机制层落盘同目录）/ `rfc-approved.ini`（项目根 gate）/
   `ship-record.md`（dev/{W}/docs/·Deployer ship 记录）/ `dev-done.yaml` 等去点 flag（W25-D17）。
3. **唯一例外 = git 自身管理物**：`.git/` / `.gitignore` 保留点前缀——它们属 git 域惯例，
   不属 agent 交付物（⛔ 不得以此例外为由给新交付物起点前缀名）。
4. **兼容期双认**：历史旧点名（`.rfc-approved` / `.planner-done` 等）由消费方双认——presence
   优先先认新名·无则回退旧名（存量项目不断链）；**新落地一律写新名**·旧名只读不再新写。
