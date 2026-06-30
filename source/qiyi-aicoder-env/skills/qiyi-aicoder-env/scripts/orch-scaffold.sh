#!/usr/bin/env bash
# orch-scaffold.sh — Orchestrator 编排脚手架（W25-S6 D12 + S7-DP2 D16 · W27-S2 一次修齐）
# 固化「确定性编排胶水」让主会话别再手工漏（W24 实证漏 per-story 落盘 + 多 Story 按聚合返工）。
# 参考 qiyi-aicoder-plugins/scripts/bump.sh 风格（纯工具·set -euo·dry-run 友好）。
#
# W27-S2 修齐（DP1-DP4/DP6）：
#   - run_gate code-root 探测（治 backlog「run_gate 自举没传 --code-root 致 gate-all 假 needs_ceo」）
#   - 项目根守卫（静默错位变显式拒绝）
#   - usage heredoc 化（行号截取版行号漂移即 usage 错文案）
#   - 新增 --mark-shipped 子命令（接 ship-gate advance_sprint_status·W26 P22/DR4 兑现）
#   - gate-all 门禁 JSON 自动落 evaluator/evidence/（M6 留痕·治 W26 verdict 漏落执行漏）
#
# ⛔ 边界红线（D12 边界铁律·RFC §1.7 / §1.9 非目标）：本脚本只固化**确定性步骤**——
#    建骨架 / 写 flag 占位 / 批量跑门禁 / 推 sprint-status / 打印 dispatch 模板。
#    流程决策一律不做、仍归主 agent：
#      - triage（reviewer 严重性核实 / verdict 覆写裁定）
#      - needs_ceo（门禁 fail 是否推 CEO 兜底卡）
#      - 范围拍板（Story 拆分粒度 / 是否纳入某改动）
#    脚本越界做编排决策即违背「环境管家不做编排」定位（§1 职责边界）。

set -euo pipefail

SKILL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GATE="$SKILL_ROOT/templates/ship-gate/qiyi-ship-gate.py"

# flag 占位三件（D17 去点新名·gate 兼容期双认旧名 .dev-done.yaml）
FLAGS=("dev-done.yaml" "unit-pass.yaml" "mock-integration-pass.yaml")

# ── usage（DP3·heredoc 化治根：行号截取版行号漂移即 usage 错文案）──
usage() {
    cat <<'USAGE_EOF'
用法:
  orch-scaffold.sh <W> <story>                 建单 Story per-story 骨架 + flag 占位
  orch-scaffold.sh <W> --stories s1,s2,s3      批量建多 Story 骨架（一开始 per-story 布局·D10）
  orch-scaffold.sh <W> --gate <story>          跑单 Story 门禁（封装 qiyi-ship-gate.py·自动探测 --code-root）
  orch-scaffold.sh <W> --gate-all s1,s2,s3     批量门禁循环 + 每 story 门禁 JSON 落 evaluator/evidence/（M6 留痕）
  orch-scaffold.sh <W> --mark-shipped <story>  ship 后推 sprint-status 该 story → shipped（接 advance_sprint_status）
  orch-scaffold.sh --dispatch-template <agent> <W> <story>  打印 dispatch prompt 模板（D16·D13 当轮生效办法）

环境变量:
  ORCH_CODE_ROOT  显式指定门禁 --code-root（优先于 skills/qiyi-aicoder-env/ 自动探测）
USAGE_EOF
}

# ── 项目根守卫（DP2·W27-S2）：cwd 须含 dev/ 或 .claude-plugin/ 或 DEV-REPO-MARKER.md 任一·
#    全缺则拒绝（非 0 退出）并提示 cd——骨架建错位置从静默错位变显式拒绝。
#    round2 #E：拒绝文案补业务仓首次使用引导（新业务仓三判据天然全缺·只提示 cd 是死路）。
require_project_root() {
    if [ -d "dev" ] || [ -d ".claude-plugin" ] || [ -f "DEV-REPO-MARKER.md" ]; then
        return 0
    fi
    {
        echo "⛔ 当前目录不是项目根：缺 dev/ 与 .claude-plugin/ 与 DEV-REPO-MARKER.md（三判据全缺）。"
        echo "   跑错目录：请先 cd 到项目根再跑 orch-scaffold.sh（防骨架/门禁工件建错位置）。"
        echo "   业务仓首次使用（项目根本来就还没有三判据）：在项目根先 mkdir dev 再重跑即可"
        echo "   （dev/ 即编排工件根·布局见 templates/pack/artifact-layout.md）。"
    } >&2
    exit 1
}

# ── 参数清洗（防 ../ 路径越界 mkdir·呼应批1 read_active_w 同款防御·round2 #3）──
#   W 形如 W123；story 形如 W123-S4。非法格式（含 ../ / 斜杠 / 空格等）一律拒绝退 1。
validate_w() {
    [[ "$1" =~ ^W[0-9]+$ ]] || { echo "⛔ 非法 W: '$1'（须形如 W123·拒含 ../ 等路径片段）" >&2; exit 1; }
}
validate_story() {
    [[ "$1" =~ ^W[0-9]+-S[0-9]+$ ]] || { echo "⛔ 非法 story: '$1'（须形如 W123-S4·拒含 ../ 等路径片段）" >&2; exit 1; }
}
# round2 #C：W↔story 前缀一致性——story 必须以 "$W-" 开头。
#   `orch-scaffold.sh W27 --gate W26-S1` 这类错位原静默接受 → 工件落错 W 目录（dev/W27/ 下
#   出现 W26-S1）；改显式拒绝退 1 并提示两值。所有「同时收 W + story」的动作前置调用
#   （build_skeleton / run_gate / mark_shipped / dispatch_template / gate-all 循环 mkdir 前）。
validate_w_story_match() {
    local W="$1" story="$2"
    if [[ "$story" != "$W-"* ]]; then
        echo "⛔ W↔story 前缀错位: W='$W' 但 story='$story'（story 须以 '$W-' 开头·防工件落错 W 目录）" >&2
        exit 1
    fi
}

# ── 建单 Story per-story 骨架（subagent-share/{story}/{generator,evaluator,reviewer}/evidence）──
build_skeleton() {
    local W="$1" story="$2"
    validate_w "$W"; validate_story "$story"; validate_w_story_match "$W" "$story"
    local base="dev/$W/subagent-share/$story"
    for agent in generator evaluator reviewer; do
        mkdir -p "$base/$agent/evidence"
    done
    # generator flag 占位（空占位·真值由 Generator TDD 走完回填证据块·禁交付空 flag）
    for flag in "${FLAGS[@]}"; do
        local fpath="$base/generator/$flag"
        [ -e "$fpath" ] || printf '# %s 占位（Generator TDD 完成后回填证据块·禁交付空 flag）\nstory: %s\nstatus: placeholder\n' "$flag" "$story" > "$fpath"
    done
    echo "✅ 骨架: $base/{generator,evaluator,reviewer}/evidence + generator flag×3 占位"
}

# ── 跑单 Story 门禁（封装确定性步骤·triage/needs_ceo 仍归主 agent）──
# artifact-root 必传 per-W（dev/$W）·与 build_skeleton 的 dev/$W/subagent-share/$story 落点对齐：
#   gate 按 {artifact_root}/contract.yaml + {artifact_root}/subagent-share/{story}/ 读·
#   裸 dev 顶层在 per-W 隔离布局下恒 file_missing 假 fail（W25 自身 per-W 隔离在脚手架复发·round2 修）。
# code-root 探测（DP1·W27-S2·治 backlog「run_gate 自举没传 --code-root 致 gate-all 假 needs_ceo」）：
#   显式 ORCH_CODE_ROOT 优先 > cwd 存在 skills/qiyi-aicoder-env/ 即自动传 > 两者皆无不硬塞
#   （维持 gate 自身解析·不塞不存在路径）。
run_gate() {
    local W="$1" story="$2"
    validate_w "$W"; validate_story "$story"; validate_w_story_match "$W" "$story"
    local code_root="${ORCH_CODE_ROOT:-}"
    if [ -z "$code_root" ] && [ -d "skills/qiyi-aicoder-env" ]; then
        code_root="skills/qiyi-aicoder-env"
    fi
    local -a extra=()
    if [ -n "$code_root" ]; then
        extra=(--code-root "$code_root")
    fi
    # ${extra[@]+...} 守空数组（bash 3.2 set -u 下空数组裸展开报 unbound variable）
    python3 "$GATE" "$story" --artifact-root "dev/$W" ${extra[@]+"${extra[@]}"}
}

# ── --mark-shipped（DP4·W27-S2）：接 ship-gate advance_sprint_status——ship 后把
#    dev/$W/sprint-status.yaml 目标 story 状态真推 shipped（W26 P22/DR4 状态机推进兑现·
#    只推目标 story 不碰其它·失败非 0 退出不静默假成功）。
mark_shipped() {
    local W="$1" story="$2"
    validate_w "$W"; validate_story "$story"; validate_w_story_match "$W" "$story"
    python3 - "$GATE" "dev/$W" "$story" <<'PY_EOF'
import importlib.util
import sys
from pathlib import Path

gate_py, artifact_root, story = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location("qiyi_ship_gate_for_mark_shipped", gate_py)
mod = importlib.util.module_from_spec(spec)
sys.modules["qiyi_ship_gate_for_mark_shipped"] = mod  # 先注册再 exec（dataclass 解析 __module__ 需在 sys.modules）
spec.loader.exec_module(mod)
ok = mod.advance_sprint_status(Path(artifact_root), story, "shipped")
if not ok:
    print(f"⛔ --mark-shipped 失败：{artifact_root}/sprint-status.yaml 缺失、"
          f"或未找到 story {story}（推进失败不静默假成功）", file=sys.stderr)
    sys.exit(1)
print(f"✅ sprint-status: {story} → shipped（{artifact_root}/sprint-status.yaml）")
PY_EOF
}

# ── dispatch prompt 模板（D16 模板化 + D13 当轮改 agent 必显式带新行为生效办法）──
dispatch_template() {
    local agent="$1" W="$2" story="$3"
    validate_w "$W"; validate_story "$story"; validate_w_story_match "$W" "$story"
    cat <<EOF
你是 qiyi-${agent}。本 Story = ${story}。先读 dev/${W}/contract.yaml + stories.yaml。
⚠️【D13 当轮生效办法·仅当本 Story 改了你的提示词时加】本轮你的花名册版本是旧版，
   本 Story 新增行为 = <X>，本轮 dispatch 按 <X> 执行（不靠重启·重启只为持久化下轮）。
产出 per-story 落 dev/${W}/subagent-share/${story}/${agent}/，按 artifact-layout.md。
EOF
}

# ───────────────────────── 参数分发 ─────────────────────────
[ $# -lt 1 ] && { usage; exit 1; }

case "$1" in
    -h|--help) usage; exit 0 ;;
esac

# DP2 项目根守卫：-h/--help 之外的一切动作前置校验 cwd（建骨架/门禁/推状态都写盘·错位即拒绝）
require_project_root

case "$1" in
    --dispatch-template)
        # --dispatch-template <agent> <W> <story>
        [ $# -lt 4 ] && { echo "⛔ 用法: orch-scaffold.sh --dispatch-template <agent> <W> <story>" >&2; usage; exit 1; }
        dispatch_template "$2" "$3" "$4"
        exit 0 ;;
esac

W="$1"; shift
[ -z "${1:-}" ] && { echo "⛔ 缺 story / 子命令" >&2; usage; exit 1; }

case "$1" in
    --stories)
        # 批量建多 Story 骨架（一开始 per-story 布局·D10）
        [ -z "${2:-}" ] && { echo "⛔ --stories 缺 story 列表" >&2; usage; exit 1; }
        IFS=',' read -ra STORIES <<< "$2"
        for s in "${STORIES[@]}"; do build_skeleton "$W" "$s"; done
        ;;
    --gate)
        [ -z "${2:-}" ] && { echo "⛔ --gate 缺 story" >&2; usage; exit 1; }
        run_gate "$W" "$2" ;;
    --gate-all)
        [ -z "${2:-}" ] && { echo "⛔ --gate-all 缺 story 列表" >&2; usage; exit 1; }
        IFS=',' read -ra STORIES <<< "$2"
        rc=0
        for s in "${STORIES[@]}"; do
            echo "─── 门禁: $s ───"
            # DP6/M6 留痕：每 story 门禁 JSON 自动落 dev/$W/subagent-share/$s/evaluator/evidence/
            #   （治 W26 verdict 漏落执行漏·留痕是确定性步骤·verdict 裁定仍归主 agent）
            #   round2 #C：前缀校验在 mkdir 前——错位项整跑拒绝·evidence 错位目录零残留。
            validate_w "$W"; validate_story "$s"; validate_w_story_match "$W" "$s"
            evid_dir="dev/$W/subagent-share/$s/evaluator/evidence"
            mkdir -p "$evid_dir"
            gate_out=""
            if ! gate_out="$(run_gate "$W" "$s")"; then
                rc=1   # ⛔ 边界：脚本只汇报 fail·是否推 CEO 兜底卡（needs_ceo）由主 agent 拍板
            fi
            if [ -n "$gate_out" ]; then
                printf '%s\n' "$gate_out"
                printf '%s\n' "$gate_out" > "$evid_dir/gate-$s-$(date +%Y%m%d-%H%M%S).json"
            fi
        done
        exit $rc ;;
    --mark-shipped)
        [ -z "${2:-}" ] && { echo "⛔ --mark-shipped 缺 story" >&2; usage; exit 1; }
        mark_shipped "$W" "$2" ;;
    *)
        # 单 Story 骨架
        build_skeleton "$W" "$1" ;;
esac
