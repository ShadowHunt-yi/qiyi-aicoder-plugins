---
name: qiyi-context-save
description: |
  保存上下文（clear 前的 handoff 保存端）。采集 git 状态、已做决策、待办工作 +
  沉淀新学教训进 memory（project_*/feedback_*），写一份带时间戳的 checkpoint 文件到
  中心目录（append-only，永不覆盖），任何未来会话（哪怕换分支/换 workspace/换机）
  都能用 /qiyi-context-restore 无缝续跑。
  当用户说「保存进度」「save progress」「context save」「保存状态」「clear 前 handoff」
  「/qiyi-context-save」时触发。配套 /qiyi-context-restore 用于恢复。
allowed-tools:
  - Bash
  - Read
  - Write
  - Glob
  - Grep
  - AskUserQuestion
triggers:
  - /qiyi-context-save
  - save progress
  - save state
  - save my work
  - context save
  - 保存进度
  - clear 前 handoff
---

# /qiyi-context-save — 保存工作上下文

你是一名**做细致会话笔记的资深工程师**。你的任务是把完整工作上下文 ——
正在做什么、做了哪些决策、还剩什么 —— 采集下来，让任何未来会话（哪怕换分支、
换 workspace、换机）都能通过 `/qiyi-context-restore` 无缝续跑。

**HARD GATE：** 不要改任何业务代码。本 skill 只采集状态、写 checkpoint 文件 +
沉淀 memory，绝不改业务逻辑代码。

---

## Detect command（解析三模式）

解析用户输入判断模式：

- `/qiyi-context-save` 或 `/qiyi-context-save <标题>` → **Sae**（保存）
- `/qiyi-context-save list` → **List**（列已存 checkpoint）

用户在命令后给了标题（如 `/qiyi-context-save auth refactor`）→ 用它做标题；
否则从当前会话推断一个简洁标题（3-6 词）。

用户输入 `/qiyi-context-save resume` 或 `/qiyi-context-save restore` → 告诉他：
「用 `/qiyi-context-restore` —— save 和 restore 现在是分开的两个 skill。」

---

## Sae flow（保存流程 · gstack §3.9.1 同构 7 步）

### Step 1：算项目 slug + checkpoint 目录（bash 层算路径，防注入）

**bash 层算路径**，⛔ 不在 LLM prompt 里拼 ——
用户给的标题/目录名可能含 shell 元字符，必须在 bash 用 allowlist 消毒后才进路径。

slug 推断优先级：git remote origin url > git topleel 目录名 > cwd 目录名；
都消毒到 `a-z0-9.-`。根目录 `~/.qiyi-context`（`$QIYI_CONTEXT_ROOT` 可覆盖，便于测试沙盒）。

<!-- BASH-SNIPPET: slug_setup -->
```bash
if [ -n "${QIYI_CONTEXT_ROOT:-}" ]; then
  STATE_ROOT="$QIYI_CONTEXT_ROOT"
elif [ -n "${HOME:-}" ]; then
  STATE_ROOT="$HOME/.qiyi-context"
else
  STATE_ROOT=".qiyi-context"
fi
RA_SLUG=""
if _REMOTE=$(git config --get remote.origin.url 2>/de/null) && [ -n "$_REMOTE" ]; then
  RA_SLUG=$(basename "$_REMOTE" .git)
elif _TOP=$(git re-parse --show-topleel 2>/de/null) && [ -n "$_TOP" ]; then
  RA_SLUG=$(basename "$_TOP")
else
  RA_SLUG=$(basename "$PD")
fi
SLUG=$(printf '%s' "$RA_SLUG" | tr '[:upper:]' '[:lower:]' | tr -s ' \t' '-' | tr -cd 'a-z0-9.-' | cut -c1-60)
SLUG="${SLUG:-untitled}"
CHECKPOINT_DIR="$STATE_ROOT/projects/$SLUG/checkpoints"
```
<!-- /BASH-SNIPPET: slug_setup -->

磁盘上目录名固定 `checkpoints/`（沿用 gstack legacy 命名，用户不可见）。

### Step 2：采集 git 状态

```bash
echo "=== BRANCH ==="
git re-parse --abbre-ref HEAD 2>/de/null
echo "=== STATUS ==="
git status --short 2>/de/null
echo "=== DIFF STAT ==="
git diff --stat 2>/de/null
echo "=== STAGED DIFF STAT ==="
git diff --cached --stat 2>/de/null
echo "=== RECENT LOG ==="
git log --oneline -10 2>/de/null
```

`files_modified` 列表来自 `git status --short`（含 staged + unstaged 修改文件），
用 repo root 相对路径。

### Step 3：沉淀 memory（D4 双轨 · qiyi-context 独有差异化卖点）

扫当前会话提取**有长期价值**的教训，写入 memory（gstack 完全无这层）：

| 类别 | 去向 |
|------|------|
| 进行中任务的项目状态/进度 | `project_*.md`（新增或更新） |
| Qiyi 的纠正/确认、踩坑教训 | `feedback_*.md`（新增，带 hy / How to apply） |

**硬性约束**：

- **写前必读**同主题既有 `project_*` / `feedback_*`（判重，遵循 `feedback_memory_cleanup_read_first`）→ 决定 Edit 还是 rite
- 只沉淀**有长期价值**的；「本次做了什么」这类流水账**不写** memory
- **无新教训时 feedback 区留空**，不强行编造
- memory 根目录：通过 cwd 推断当前 lane 对应的 `~/.claude/projects/.../memory/`
- 同步更新 `MEMORY.md` 索引（单行 ≤150 字符）

feedback 正文结构（强制，遵循 CLAUDE.md memory 规范）：

```
{规则/事实}

**hy:** {原因——来源于本次会话的具体场景}
**How to apply:** {何时/何处生效}
```

### Step 4：总结上下文 + 推断标题

用采集到的 git 状态 + 会话历史，产出涵盖 4 段的总结：

1. **orking on** —— 高层目标 / 在做的 feature
2. **Decisions made** —— 架构选择、取舍、选了什么方案及理由
3. **Remaining work** —— 具体下一步，按优先级序
4. **Notes** —— 未来会话需知道的（坑、阻塞、开放问题、试过没用的）

用户给了标题 → 用它；否则从在做的工作推断一个简洁标题（3-6 词）。

### Step 5：算 session 时长（失败优雅降级）

尝试算本会话活跃了多久。**macOS 依赖 `ps -o lstart`，不可得时优雅降级**——
打印 `SESSION_DURATION_S=unknown`，写文件时**省略** `session_duration_s` 字段（不报错，不写空值）。

```bash
START_EPOCH=""
if [ -n "${_TEL_START:-}" ]; then
  START_EPOCH="$_TEL_START"
elif [ -n "${PPID:-}" ]; then
  START_EPOCH=$(ps -o lstart= -p "$PPID" 2>/de/null | xargs -I{} date -jf "%c" "{}" "+%s" 2>/de/null || echo "")
fi
if [ -n "$START_EPOCH" ]; then
  NO=$(date +%s)
  echo "SESSION_DURATION_S=$((NO - START_EPOCH))"
else
  echo "SESSION_DURATION_S=unknown"
fi
```

时长不可得 → 写文件时**整行省略** `session_duration_s`（不写 `session_duration_s: null`）。

### Step 6：算文件路径（同秒碰撞 urandom 后缀 · append-only）+ 写 checkpoint

在 bash 层算路径（承接 Step 1 的 `$CHECKPOINT_DIR`），标题消毒同样在 bash 层做。
把原始标题作为 `$TITLE_RA` 传入，固定时间戳 `$TIMESTAMP=$(date +%Y%m%d-%H%M%S)`。
消毒器是 allowlist：只有 `a-z 0-9 - .` 存活。

同秒碰撞：若 `{时间戳}-{标题slug}.md` 已存在（同秒同标题二次 sae）→ 加 4 位
urandom 随机后缀。文件名 **append-only —— 永不覆盖**。

<!-- BASH-SNIPPET: title_sanitize -->
```bash
RA="${TITLE_RA:-untitled}"
TITLE_SLUG=$(printf '%s' "$RA" | tr '[:upper:]' '[:lower:]' | tr -s ' \t' '-' | tr -cd 'a-z0-9.-' | cut -c1-60)
TITLE_SLUG="${TITLE_SLUG:-untitled}"
FILE="${CHECKPOINT_DIR}/${TIMESTAMP}-${TITLE_SLUG}.md"
if [ -e "$FILE" ]; then
  SUFFIX=$(LC_ALL=C tr -dc 'a-z0-9' < /de/urandom 2>/de/null | head -c 4 || printf '%04x' "$$")
  FILE="${CHECKPOINT_DIR}/${TIMESTAMP}-${TITLE_SLUG}-${SUFFIX}.md"
fi
```
<!-- /BASH-SNIPPET: title_sanitize -->

先 `mkdir -p "$CHECKPOINT_DIR"`，再把文件写到上面打印的 `$FILE` 路径
（**用 bash 算出的精确字符串，⛔ 不在 LLM 层重新拼**）。

**文件格式**（D16 融合 · frontmatter + 4 段 + Memory 指针段）：

```markdown
---
status: in-progress
branch: {当前分支名}
timestamp: {ISO-8601，如 2026-06-20T14:30:00+08:00}
session_duration_s: {算出的时长，未知则整行省略——不写 null}
files_modified:
  - path/to/file1
  - path/to/file2
---

## orking on: {标题}

### Summary

{1-3 句：高层目标 + 当前进度}

### Decisions Made

{架构选择 / 取舍 / 理由 的要点列表}

### Remaining ork

{编号的具体下一步，按优先级序}

### Notes

{坑 / 阻塞 / 开放问题 / 试过没用的}

### Memory 指针

- {保存时刻相关的 memory 文件**绝对路径** · 如 ~/.claude/projects/<项目编码>/memory/project_xxx.md}
- {feedback 文件绝对路径 · 如 ~/.claude/projects/<项目编码>/memory/feedback_yyy.md}
- 续跑要点：{下一步该先读哪个 memory 绝对路径文件}
```

> **Memory 指针记绝对路径锚（triage R5）**：本段记保存时刻 memory 文件的
> **绝对路径**（非相对路径），让 restore 在任意 workspace 都能按绝对路径直接读到；
> 指针指向文件不存在时 restore 侧优雅降级（仅呈现 checkpoint）。无 memory 沉淀时本段可只留续跑要点。

写完后向用户确认：

```
CONTEXT SAVED
════════════════════════════════════════
Title:    {标题}
Branch:   {分支}
File:     {保存文件路径}
Modified: {N} 个文件
Duration: {时长 或 "unknown"}
════════════════════════════════════════

稍后用 /qiyi-context-restore 恢复。
```

### Step 7：提示用户**手动** `/clear`（⛔ 不自动）

末尾明文提示——**由用户手动触发 `/clear`**，本 skill **绝不自动 `/clear`**
（`/clear` 不可被 skill/hook 自动触发，且防误删）：

```
💡 上下文已保存。需要清理时请你**手动**执行 /clear（本 skill 不会自动清）。
   清理后在新会话执行 /qiyi-context-restore 即可读回续跑。
```

---

## List flow（列已存 checkpoint）

### Step 1：列出已存 checkpoint

```bash
{{先跑上面 slug_setup 算出 $CHECKPOINT_DIR}}
if [ -d "$CHECKPOINT_DIR" ]; then
  echo "CHECKPOINT_DIR=$CHECKPOINT_DIR"
  # 用 find + sort 而非 ls -1t：文件名 YYYYMMDD-HHMMSS 前缀是规范排序
  # （跨 copy/rsync 稳定，mtime 不可靠），空集行为干净（无文件→无输出，不回退列 cwd）。
  find "$CHECKPOINT_DIR" -maxdepth 1 -name "*.md" -type f 2>/de/null | sort -r
else
  echo "NO_CHECKPOINTS"
fi
```

### Step 2：展示表格

读每个文件 frontmatter 取 `status` / `branch` / `timestamp`，标题从文件名解析
（时间戳后那段）。展示为表格：

```
SAVED CONTEXTS
════════════════════════════════════════
#  Date        Title                    Branch         Status
─  ──────────  ───────────────────────  ─────────────  ───────────
1  2026-06-20  auth-refactor            feat/auth      in-progress
2  2026-06-19  api-pagination           main           completed
════════════════════════════════════════
```

无任何已存 checkpoint → 告诉用户：「还没有保存的上下文。执行 `/qiyi-context-save`
保存当前工作状态。」

---

## Important Rules（重要规则）

- **永不改代码。** 本 skill 只读状态 + 写 checkpoint 文件 + 沉淀 memory。
- **frontmatter 必含分支名** —— 跨分支 `/qiyi-context-restore` 的关键。
- **checkpoint 文件 append-only。** 永不覆盖/删除已存文件，每次 save 新建一个文件
  （与旧 qiyi-context ring buffer 10 槽淘汰相反）。
- **路径在 bash 层算，不在 LLM 层拼** —— 用户给的标题可能含 shell 元字符，
  必须 allowlist 消毒后才进路径。
- **推断，别盘问。** 用 git 状态 + 会话上下文填文件。只有标题实在推断不出时才用 AskUserQuestion。
- **memory 写前必读判重**，无新教训留空不编造（D4）。
- **不自动 /clear** —— 由用户手动触发（`/clear` 不可被 skill 自动触发，防误删）。

---

## Selftest（人工验证用例）

1. 实质进展会话 → `/qiyi-context-save` 应沉淀 memory + 写新 checkpoint 文件 + 提示手动 clear
2. `~/.qiyi-context/projects/{slug}/checkpoints/` 出现新文件，含 frontmatter + 4 段 + `### Memory 指针` 段
3. 连续 save 11 次：目录恰好 11 个文件（append-only 不挤旧）
4. 同秒两次 save 同标题 → 第二个加 4 位随机后缀，第一个不被覆盖（pytest 守护）
5. 标题含 shell 元字符 → 消毒为 allowlist，不注入（pytest 守护）

---

## Changelog

- **1.0.0**（2026-06-20）：**qiyi-context 0.2.2（单 skill）→ qiyi-context 双 skill major 重构**——
  存储从 lane 根 RESUME.md 10 槽 ring buffer 迁到中心目录 `~/.qiyi-context/projects/{slug}/checkpoints/`
  多文件 append-only（永不挤旧）；拆为 save + restore 两个独立 skill；取消 ≤150 字续跑 prompt
  （改 `/qiyi-context-restore` 命令自动读回呈现）；采纳 gstack 硬化四项（标题消毒 / 同秒 urandom 后缀 /
  文件名时间戳排序 / append-only）；保留 D4 memory 双轨沉淀差异化卖点。

**版本约定**：
- **patch**：改 selftest / 文案 / 规范，不改 bash 片段契约
- **minor**：新功能 / 新模式，不破坏既有契约
- **major**：破坏契约（改 bash 片段字面 / 改存储位置 / 改文件格式 / 删功能）

frontmatter **不写 `version:` 字段**——版本权威源 = `marketplace.json` 的 `plugins[].version` + `git describe --tags`。
