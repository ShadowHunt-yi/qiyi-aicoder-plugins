---
title: feedback_rfc_traps — RFC 评审历史踩坑教训（W9 自包含 gap / W10 执行 gap / W11 卡死 gap）
created: 2026-05-23
story: W12
related_agents: [qiyi-reviewer]
飞书文档：N/A（项目级 memory，未单独建飞书节点；权威源 = 项目 RFC 历史复盘）
---

# feedback_rfc_traps · RFC 评审历史踩坑教训

> 本 memory 是 **W12 D 层 agent (`qiyi-reviewer`)** 评估 RFC 时的『历史 trap 对照清单』。
> 主 agent dispatch D 层 agent 时把本文件路径传给 agent，agent 用 Read 工具载入、
> 按本清单逐类检查目标 RFC 是否重蹈覆辙。

## 用法（给 qiyi-reviewer agent 看的）

评目标 RFC 时，对每个 trap 类型问：
1. 本 RFC 在『设计点』段是否考虑了这类 gap？
2. 设计点到 Story 之间是否补齐了 trap 提示的盲点？
3. 若发现重蹈覆辙 → 列入「评项④ 落地缺口」的『重大疑点 🔴』。

## Trap 1：自包含分发 gap（W9 教训）

**症状**：RFC 写了「自包含分发」「plugin 内备件」，但没说**谁负责把备件装到哪个目录**。

**实际坑**：W9 ship 后用户装上 plugin，发现备件文件确实在 plugin 内，但没自动落到
`~/.claude/scripts/` 或 `~/.claude/agents/`——用户首次调用时遇到「找不到脚本」/
「找不到 agent」。

**根因**：RFC 把『分发自包含』理解为「备件在 plugin 内」就完事，漏了『安装链路』那一步。

**评估 RFC 时怎么对照**：
- 任何提到「分发」「自包含」「备件」的 RFC 段落，必须配套答案：
  - 备件源在哪？（plugin 内哪个目录？）
  - 落位目标在哪？（用户机的哪个目录？）
  - 谁负责把源 → 目标的搬运？（哪个脚本？哪个 agent？）
  - 何时触发搬运？（skill 调用前置？显式命令？install hook？）

## Trap 2：执行 gap（W10 教训）

**症状**：RFC 写了「自愈链路」「auto-heal」，但没说**何时触发**这条链路。

**实际坑**：W10 设计了 `qiyi_env_check.py --mode auto-heal`，但用户首次安装 plugin 时
不会自动调它——只有用户显式跑 `/qiyi-aicoder-env` 才触发；用户首次 `claude code` 进项目
直接被吞掉自愈机会。治根方案：把 `auto-heal` 调用嵌进 SKILL.md §0「skill 被调用时
先跑 selftest + auto-fix」（每次调用都跑，幂等）。

**根因**：RFC 设计了『能自愈』，但没设计『何时自愈』；触发时机被隐式假设为「用户会自己跑」。

**评估 RFC 时怎么对照**：
- 任何提到「自愈」「auto-heal」「自动修复」的 RFC 段落，必须配套答案：
  - 谁触发？（skill 调用前置 / hook / 显式命令）
  - 触发频率？（每次 / 首次 / 定时 / 按需）
  - 触发失败怎么办？（fallback / 告警 / 阻塞）
  - 已经修过的不重复触发？（幂等约束）

## Trap 3：卡死 gap（W11 教训）

**症状**：RFC 写了「subagent 心跳监控」「watchdog 守护」，但没说**subagent 真卡死时谁负责发卡片通知**。

**实际坑**：W11 设计了 `qiyi-agent-watchdog.py` daemon 监 subagent 心跳，但 watchdog
自己跑在 subagent 旁边——subagent 卡死 watchdog 落 `abort.yaml` 后，谁去看 abort.yaml？
谁推飞书 IM 卡片给用户？设计点漏了「发现 abort → 推卡片」这一段，导致用户
盲等到天荒地老（直到主动检查 `.agent-abort/` 才知道卡死了）。原治根：watchdog 自己
推 IM 卡片（复用 `.qiyi/user.yaml` 的 `feishu_open_id`）。

**⚠️ 2026-06-01 更新（qiyi-generator parse-fail 复盘 · 推翻原治根）**：上述"watchdog 自己推
IM 卡片"治根已被证伪——问题不是「通知通道漏了」这么浅，而是 **watchdog 心跳 daemon 这套设计
本身就是反模式**：① 三次 dogfood 从未真正通电（主会话执行 watchdog 0 次 · 空转死链）；
② subagent 自写心跳结构化副产物诱发 generator 工具调用 parse-fail（精确卡第 17 调用）。
真治根 = 删整个 watchdog 链路，卡死检测改 harness 原生 subagent 超时（RFC v0.2 D1/D2/D3 ·
P1 v3.1.0 删心跳 + P2 v3.2.0 删 watchdog）。

**根因**：RFC 把『心跳监控』理解为「检测到异常」就完事，漏了『异常通知通道』——更深一层，
把『卡死检测』理解为「需要自建 watchdog daemon」本身就是反模式（harness 已有原生超时）。

**评估 RFC 时怎么对照**：
- 任何提到「监控」「watchdog」「异常处理」「检测」的 RFC 段落，必须配套答案：
  - 检测到异常后做什么？（仅落档案？推消息？还是兜底重试？）
  - 通知通道是什么？（飞书 IM？日志？邮件？）
  - 通知目标谁？（用户？某个 ops 角色？）
  - 用户怎么知道这条通道生效？（dogfood 一次？）
  - ⛔ **见「subagent 自写心跳 / 主会话起 daemon」类卡死检测一律标反模式**——与 Agent
    同步 dispatch 不匹配（qiyi-generator parse-fail 实证），导向 harness 原生 subagent 超时。

## Trap 4：通用化破坏（W11 NFR17 教训）

**症状**：RFC 提到用户名 / 身份，硬编码具体名字（如 `qiyi` / `ceo`）。

**实际坑**：W11 R2 一度把 `display_name` 默认值写成 `qiyi`，下游 marketplace 用户装上后
看见自己被叫『qiyi』。治根：硬铁律 NFR17—— display_name 一律用户输入，禁默认值。

**评估 RFC 时怎么对照**：
- 任何提到具体用户名 / ID / 身份的 RFC 段落，问：
  - 这个值是用户输入还是 RFC 硬编码？
  - marketplace 多用户分发后会不会冲突？
  - 通用化铁律有没有写进 NFR？

## Trap 5：范围漂移（红线 3 教训）

**症状**：RFC 起手讲『治 X 问题』，但中段悄悄混入『顺便加 Y 功能』。

**实际坑**：W14 ship-gate v0.2 RFC 起手讲『治 a=0 误读』，但中段把『contract `file` 字段』
也塞进来（属另一个真目标）。治根：拆成独立段落明示「W14 = X + Y 两个并行问题」。

**评估 RFC 时怎么对照**：
- 把 RFC 「问题陈述」段的真目标提炼成 1 句话，再扫每段方案：
  - 这段是直接服务那 1 句话吗？
  - 如果不是，应该独立成新 Story 还是合理子项？

## Trap 6：治标伪装成治根（红线 4 教训）

**症状**：RFC 用 if/else 特例代替架构修复，且没标「⚠️ 临时方案」。

**实际坑**：W11 路 2 RCE 一度被 Reviewer 路 2 反复要求加白名单（治标），治根是
重构 sandbox。若 RFC 选治标必须明文双标识。

**评估 RFC 时怎么对照**：
- 方案每步问「这是修病灶还是改症状？」
- 改症状必须答「为什么先治标？治根路径是什么？什么时候补？」
- 缺『⚠️ 临时方案』图标 + 4 汉字双标识 → 重大疑点。

## 维护

- 新 trap 类型由复盘阶段沉淀，每个 Story 复盘时问「这次有没有新的 RFC 评审盲点？」
- 已闭环的 trap 保留在本文件作历史教训对照清单（不删除）
- D 层 agent 评估时按所有列出的 trap 类型逐项对照
