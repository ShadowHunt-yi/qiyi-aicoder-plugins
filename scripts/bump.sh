#!/usr/bin/env bash
# bump.sh — qiyi-aicoder-plugins marketplace skill 版本号 bump 工具（纯发布）
# 配套飞书 v0.6 §2.6（版本号体系）+ §10.7（bump 规则）
# 用法: bump.sh <skill-name> <patch|minor|major> [--apply]
# 默认 dry-run（只显示要做什么）；加 --apply 真跑（改 version → 收窄 add → 自检 → commit → push → tag）
#
# P2B-S2（飞书 P2-b 发布/升级链路 RFC v0.3 A2 · Qiyi 2026-06-01 评审通过）：
#   bump.sh 回归纯发布工具——
#   - 删开发位→source 全量同步步骤（开发位同步由 dev clone 流程自理，bump 不兼做）
#   - 彻底删开发位路径选项（解析/校验/帮助/用法全清；bump 只在 marketplace 仓内操作）
#   - 收窄 git add 仅标准 plugin 组件（skills/ + .claude-plugin/ + marketplace.json）
#   - 发布前 staged 白名单自检：每个 staged 路径必匹配白名单三前缀之一，否则 abort 不 commit
#   注：本脚本内不再出现任何全量同步命令名 / 开发位路径选项字面（彻底删，grep 零命中为证）。

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MP_JSON="$REPO_ROOT/.claude-plugin/marketplace.json"

# ----- 1. 参数解析 -----
SKILL=""
BUMP_TYPE=""
APPLY=false

while [ $# -gt 0 ]; do
    case "$1" in
        --apply) APPLY=true ;;
        -h|--help)
            sed -n '2,5p' "$0" | sed 's/^# //'
            exit 0 ;;
        *)
            if [ -z "$SKILL" ]; then SKILL="$1"
            elif [ -z "$BUMP_TYPE" ]; then BUMP_TYPE="$1"
            else echo "⛔ 多余参数: $1"; exit 1
            fi ;;
    esac
    shift
done

# ----- 2. 输入校验 -----
[ -z "$SKILL" ]      && { echo "用法: $0 <skill-name> <patch|minor|major> [--apply]"; exit 1; }
[ -z "$BUMP_TYPE" ]  && { echo "⛔ 缺 bump 类型 (patch|minor|major)"; exit 1; }

case "$BUMP_TYPE" in
    patch|minor|major) ;;
    *) echo "⛔ bump 类型必为 patch/minor/major，收到: $BUMP_TYPE"; exit 1 ;;
esac

[ -f "$MP_JSON" ] || { echo "⛔ marketplace.json 不存在: $MP_JSON"; exit 1; }
command -v jq >/dev/null || { echo "⛔ 缺依赖 jq（brew install jq）"; exit 1; }

# ----- 3. 读当前版本号 -----
CURRENT=$(jq -r --arg s "$SKILL" '.plugins[] | select(.name==$s) | .version' "$MP_JSON")
if [ -z "$CURRENT" ] || [ "$CURRENT" = "null" ]; then
    echo "⛔ marketplace.json 中没找到 skill: $SKILL"
    echo "   可用 skill:"
    jq -r '.plugins[].name' "$MP_JSON" | sed 's/^/     - /'
    exit 1
fi

# ----- 4. 计算新版本号 -----
IFS='.' read -r MAJ MIN PAT <<< "$CURRENT"
case "$BUMP_TYPE" in
    patch) PAT=$((PAT + 1)) ;;
    minor) MIN=$((MIN + 1)); PAT=0 ;;
    major) MAJ=$((MAJ + 1)); MIN=0; PAT=0 ;;
esac
NEW="$MAJ.$MIN.$PAT"

# ----- 发布产物白名单（P2B-S2 · Qiyi 判断点 2=方案 A 白名单制，默认拒绝）-----
# 每个 staged 路径必须匹配以下三前缀之一，否则视为非标准组件 → abort。
# 三前缀是所有 marketplace skill 的标准结构（对照 qiyi-context/qiyi-feishu-comment 等
# source/*/ 均只含 skills/ + .claude-plugin/）。
WHITELIST_PREFIXES=(
    "source/$SKILL/skills/"
    "source/$SKILL/.claude-plugin/"
    "source/$SKILL/agents/"
    ".claude-plugin/marketplace.json"
)

# ----- 5. 打印执行计划 -----
echo "=== bump 计划 ==="
echo "  skill:      $SKILL"
echo "  当前版本:   $CURRENT"
echo "  bump 类型:  $BUMP_TYPE"
echo "  新版本号:   $NEW"
echo ""
echo "=== 将执行 5 步（按飞书 §10.7 命令清单 · 纯发布）==="
echo "  1. 改 marketplace.json: plugins[$SKILL].version $CURRENT → $NEW"
echo "  2. git add ./source/$SKILL/skills/ ./source/$SKILL/.claude-plugin/ ./source/$SKILL/agents/ .claude-plugin/marketplace.json"
echo "  3. 发布前自检: 扫 staged 清单，仅允许标准 plugin 组件（白名单四前缀），否则 abort"
echo "  4. git commit -m 'ship $SKILL v$NEW ($BUMP_TYPE)' && git push origin <branch>"
echo "  5. git tag $SKILL-v$NEW && git push origin $SKILL-v$NEW"
echo ""

# ----- 6. dry-run 退出 -----
if ! $APPLY; then
    echo "⚠️ dry-run，未动手。加 --apply 真跑。"
    exit 0
fi

# ----- 7. --apply 模式校验 -----
[ ! -d "$REPO_ROOT/source/$SKILL" ] && { echo "⛔ 目标 skill 目录不存在: $REPO_ROOT/source/$SKILL"; exit 1; }

# ----- 8. 真跑 -----
cd "$REPO_ROOT"

echo "=== Step 1/5 改 marketplace.json ==="
jq --arg s "$SKILL" --arg v "$NEW" \
   '.plugins |= map(if .name==$s then .version=$v else . end)' \
   "$MP_JSON" > "$MP_JSON.tmp"
mv "$MP_JSON.tmp" "$MP_JSON"
echo "  ✅ plugins[$SKILL].version = $NEW"

echo ""
echo "=== Step 2/5 git add（仅标准 plugin 组件）==="
git add "./source/$SKILL/skills/" "./source/$SKILL/.claude-plugin/" .claude-plugin/marketplace.json
# W20-S5：plugin 原生 agents/ 是可选组件（非每个 skill 都有·如 qiyi-context/qiyi-feishu-comment
# 仅 skills/+.claude-plugin/）。仅当 agents/ 目录存在才 add——避免对无 agents/ 的 skill 因
# `git add 不存在路径` 在 set -e 下挂在 Step 2（白名单已含 source/$SKILL/agents/ 前缀放行其 staged）。
if [ -d "./source/$SKILL/agents/" ]; then
    git add "./source/$SKILL/agents/"
fi

echo ""
echo "=== Step 3/5 发布前自检（staged 白名单制）==="
# 扫 staged 清单：每个路径必匹配白名单三前缀之一，否则 abort（不 commit / 不 push / 不 tag）。
# 白名单默认拒绝——非穷举黑名单，任何未来新增的非标准组件都被拦下。
STAGED=$(git diff --cached --name-only)
VIOLATIONS=""
while IFS= read -r path; do
    [ -z "$path" ] && continue
    ok=false
    for prefix in "${WHITELIST_PREFIXES[@]}"; do
        case "$path" in
            "$prefix"*) ok=true; break ;;
        esac
    done
    if ! $ok; then
        VIOLATIONS="${VIOLATIONS}    - ${path}"$'\n'
    fi
done <<< "$STAGED"

if [ -n "$VIOLATIONS" ]; then
    echo "⛔ 发布前自检失败：staged 清单含非标准 plugin 组件，已 abort（未 commit / 未 push / 未 tag）。" >&2
    echo "   发布产物只允许标准 plugin 组件（白名单三前缀）：" >&2
    for prefix in "${WHITELIST_PREFIXES[@]}"; do
        echo "     · $prefix" >&2
    done
    echo "   以下非标准组件被拦下（应在 dev/ 收敛或 .gitignore 排除，不进发布）：" >&2
    printf '%s' "$VIOLATIONS" >&2
    echo "   修复：从 staged 移除上述组件（git restore --staged <path>）后重跑。" >&2
    exit 1
fi
echo "  ✅ staged 清单仅含标准 plugin 组件"

echo ""
echo "=== Step 4/5 git commit + push ==="
git commit -m "ship $SKILL v$NEW ($BUMP_TYPE)"
BRANCH=$(git branch --show-current)
git push origin "$BRANCH"

echo ""
echo "=== Step 5/5 git tag + push ==="
TAG="$SKILL-v$NEW"
git tag "$TAG"
git push origin "$TAG"

echo ""
echo "✅ $SKILL bump 完成: v$CURRENT → v$NEW"
echo "   git tag:  $TAG"
echo "   commit:   $(git log -1 --oneline)"
echo ""
echo "📝 别忘了同步更新 wiki 用户手册（§10.7.3 铁律）"
