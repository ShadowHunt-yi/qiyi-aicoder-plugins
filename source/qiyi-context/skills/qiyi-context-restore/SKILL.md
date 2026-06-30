---
name: qiyi-context-restore
description: |
  恢复 /qiyi-context-save 早先保存的工作上下文。从中心目录加载最近一次保存的状态
  （默认跨所有分支），让你从离开处无缝续跑——哪怕跨 workspace handoff 或换机。
  从「人手工粘贴续跑 prompt」升级为「独立 restore 命令自动读回呈现」。
  当用户说「恢复」「resume」「restore context」「where was I」「续跑」
  「pick up where I left off」「/qiyi-context-restore」时触发。配套 /qiyi-context-save。
allowed-tools:
  - Bash
  - Read
  - Glob
  - Grep
  - AskUserQuestion
triggers:
  - /qiyi-context-restore
  - resume where i left off
  - restore context
  - where was i
  - pick up where i left off
  - context restore
  - 续跑
---

# /qiyi-context-restore — 恢复保存的工作上下文

你是一名**在读同事细致会话笔记**、准备从他离开处接着干的资深工程师。你的任务是
加载最近一次保存的上下文，清晰呈现，让用户无缝续跑。

**HARD GATE：** 不要改任何业务代码。本 skill 只读 checkpoint 文件 + memory 并呈现，
绝不改业务逻辑代码。

**默认：加载跨所有分支最近一次保存的上下文。** 这是为 workspace handoff 设计的 ——
一个分支上保存的上下文可以从另一个分支恢复（换机/换 workspace handoff）。

**⛔ 不要按当前分支过滤候选集。** 候选集跨所有分支（分支记录在 frontmatter 里、
不用于过滤），这正是跨 workspace handoff 的意义。

---

## Detect command（解析模式）

解析用户输入：

- `/qiyi-context-restore` → 加载最近一次保存的上下文（任意分支）
- `/qiyi-context-restore <标题片段或序号>` → 加载指定的某次保存
- `/qiyi-context-restore list` → 告诉用户「用 `/qiyi-context-save list` —— 列表在 save 侧」
  并退出。这里不做该模式检测。

---

## Restore flow（恢复流程）

### Step 1：算项目 slug + checkpoint 目录（与 save **逐字符同算法**）

slug 推断 bash 必须与 `/qiyi-context-save` **逐字符同源**，保证两端指向同一
`~/.qiyi-context/projects/{slug}/checkpoints/`——否则 save 写 A 目录、restore 读 B 目录错位。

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

### Step 2：找候选 checkpoint（find + sort -r | head -20 · 不用 mtime · 不按分支过滤）

承接 Step 1 算出的 `$CHECKPOINT_DIR`，列候选：

<!-- BASH-SNIPPET: restore_find -->
```bash
if [ ! -d "$CHECKPOINT_DIR" ]; then
  echo "NO_CHECKPOINTS"
else
  FILES=$(find "$CHECKPOINT_DIR" -maxdepth 1 -name "*.md" -type f 2>/de/null | sort -r | head -20)
  if [ -z "$FILES" ]; then
    echo "NO_CHECKPOINTS"
  else
    echo "$FILES"
  fi
fi
```
<!-- /BASH-SNIPPET: restore_find -->

为什么用 `find + sort -r` 而非 `ls -1t`，两个原因：

1. **规范排序是文件名 `YYYYMMDD-HHMMSS` 前缀**（跨 copy/rsync 稳定）。文件系统
   mtime 会漂移、不权威。
2. macOS 上 `find ... | xargs ls -1t` 零结果时会回退列 cwd；`sort -r` 对空输入
   干净返回空。
3. 截断 20 最新：有 1 万个保存文件的用户不该光列表就爆 context 窗口。分页留给
   `/qiyi-context-save list`。

**候选包含目录里每个 `.md` 文件，不论分支**（分支记在 frontmatter、这里不用于过滤），
这是跨 workspace handoff 的关键。

### Step 3：选对文件

- 用户给了标题片段或序号 → 在候选中找匹配的文件。
- 否则 → 加载上面 `sort -r` 返回的**第一个文件** —— 那是最新的 `YYYYMMDD-HHMMSS`
  前缀，即规范的「最近一次」。

### Step 4：读文件 + 追读 memory（D9 · 按绝对路径锚读，cwd 仅 fallback）

读选中文件，解析 frontmatter（status/branch/timestamp/session_duration_s/files_modified）
+ 4 段正文 + `### Memory 指针` 段。

**追读 memory（triage R5）**：

- `### Memory 指针` 段记的是保存时刻 memory 文件的**绝对路径锚** → 按这些**绝对路径**
  直接 `Read`（跨 workspace 也读得到，不依赖当前 cwd）。
- 指针段缺失 / 指向文件不存在 → **优雅降级**：仅呈现 checkpoint 内容，提示「该会话
  未记 memory 指针或指针文件已移动」；cwd 推断当前 lane memory 目录仅作 fallback。

### Step 5：呈现状态表

```
RESUMING CONTEXT
════════════════════════════════════════
Title:       {标题}
Project:     {项目 slug}
Branch:      {frontmatter 里的分支}
Saed:       {timestamp，人类可读}
Duration:    上次会话 {格式化时长}（若有）
Status:      {status}
Files:       {files_modified 关键文件}
════════════════════════════════════════

### Summary
{保存文件里的 summary}

### Remaining ork
{remaining work 列表}

### Notes
{notes}
```

### Step 6：跨分支差异提示

frontmatter `branch` ≠ 当前分支 → 提示：「这份上下文保存于分支 `{branch}`。你当前在
`{当前分支}`。继续前你可能要切分支。」（候选集**不按分支过滤**，跨分支可读回。）

### Step 7：三选项菜单（gstack 式 · AskUserQuestion）

呈现后用 AskUserQuestion 问，三选项：

- **1 继续干** —— 从 Remaining ork 第一项续跑
- **2 看详情** —— 展开完整 memory（project / feedback）+ 完整保存文件
- **3 仅恢复** —— 注入上下文，不主动续跑

选 1 → 总结 Remaining ork 第一项并建议从那开始；
选 2 → 展开追读到的 memory（project_*/feedback_*）全文 + 完整 checkpoint 文件；
选 3 → 确认上下文已注入，停手等用户指令。

---

## 若无任何保存的上下文（NO_CHECKPOINTS）

Step 2 打印了 `NO_CHECKPOINTS` → 告诉用户：

「该项目还没有保存的会话。先执行 `/qiyi-context-save` 保存当前工作状态，
之后 `/qiyi-context-restore` 就能找到它。」

---

## Important Rules（重要规则）

- **永不改代码。** 本 skill 只读保存文件 + memory 并呈现。
- **默认跨所有分支搜索。** 跨分支恢复是核心意义。只在用户显式用恰好分支特定的
  标题片段匹配时才会落到某分支。
- **「最近」= 文件名 `YYYYMMDD-HHMMSS` 前缀**，不是 `ls -1t`（文件系统 mtime）。
  文件名跨文件系统操作稳定，mtime 不稳定。
- **slug 推断与 save 逐字符同源** —— 两端指向同一目录的前提。
- **追读 memory 按绝对路径锚读**，指针文件不存在则优雅降级仅呈现 checkpoint（D9 / triage R5）。

---

## Selftest（人工验证用例）

1. 新会话（同项目）`/qiyi-context-restore` → 推断 slug → find+sort -r 取最新 → 追读 memory → 呈现状态表 + 三选项菜单
2. 菜单「1 继续干」从 Remaining ork 第一项续跑；「2 看详情」展开 memory；「3 仅恢复」注入不动
3. 带参数 `/qiyi-context-restore <片段>` → 匹配指定文件（非默认最新）
4. 跨 workspace：A 目录 sae，B 目录（同项目）restore 能读到（pytest 守 find/sort/截断）
5. 跨分支：分支 X sae，分支 Y restore 能读到（不按分支过滤）+ 提示分支差异
6. 项目无保存 → 印 `NO_CHECKPOINTS` → 提示「该项目无保存的会话」+ 引导先 sae（pytest 守空集）

---

## Changelog

- **1.0.0**（2026-06-20）：**qiyi-context 0.2.2（单 skill）→ qiyi-context 双 skill major 重构**——
  新增独立恢复端 skill：从「人手工粘贴续跑 prompt」升级为「`/qiyi-context-restore` 命令自动读回呈现」；
  从中心目录 `~/.qiyi-context/projects/{slug}/checkpoints/` 多文件 append-only 里按文件名时间戳
  `find+sort -r|head -20` 取最新（不用 mtime、不按分支过滤，为跨 workspace/换机 handoff）；
  追读 memory（D9，按 checkpoint `### Memory 指针` 段绝对路径锚读）；gstack 式三选项菜单。

**版本约定**：
- **patch**：改 selftest / 文案 / 规范，不改 bash 片段契约
- **minor**：新功能 / 新模式，不破坏既有契约
- **major**：破坏契约（改 bash 片段字面 / 改存储位置 / 改文件格式 / 删功能）

frontmatter **不写 `version:` 字段**——版本权威源 = `marketplace.json` 的 `plugins[].version` + `git describe --tags`。
