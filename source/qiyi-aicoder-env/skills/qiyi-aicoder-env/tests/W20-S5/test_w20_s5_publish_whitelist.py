"""W20-S5 — 发布白名单配套 + .gitignore 反排除（agent 发布要过两个门）。

机械绑 dev/contract.yaml W20-S5 段（design_points W20-S5-D1/D2 + acceptance AC1/AC2/AC3
+ api_schemas.bump_publish_whitelist 含 gitignore_unignore 段）+ dev/uat/W20-S5.md。
⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）。
  权威源：飞书 https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh。

被测对象（两个 marketplace 仓外层文件 · 跨仓横切 · 非 code-root 内）：
  - 门 1（marketplace 打包门）= MARKETPLACE_ROOT/scripts/bump.sh 的 WHITELIST_PREFIXES 数组
    + git add 行 + echo 计划行（加第四前缀 source/$SKILL/agents/）。
  - 门 2（git 门 · Sky 2026-06-02 拍板 A 补 · RFC §5 漏列）= MARKETPLACE_ROOT/.gitignore 的
    source/*/* 反排除段（加 !source/*/agents/ + !source/*/agents/**）。

为什么两门都要改（实测铁证 · W20-S5 D2 + uat 前置）：
  git add ./source/$SKILL/agents/（无 -f）→ exit 1 "paths are ignored by .gitignore"。
  bump.sh 的 git add 行没有 -f。只改门 1 不改门 2 → git add 仍 exit 1 abort、
  10 个 plugin 原生 agent 发不出去、整个 W20 失败。两门都过 agent 才进 git + 进 marketplace 包。

AC ↔ test_id 映射（contract.yaml acceptance W20-S5）：
  - AC1 test_w20_s5_bump_whitelist_includes_agents_prefix          —— bump.sh 白名单数组 + git add 行含 agents/ 前缀 + 原三前缀保留
  - AC2 test_w20_s5_agents_path_passes_staged_whitelist_no_abort   —— mock staged 含 agents/ 路径 → 真 bump.sh 自检逻辑放行不 abort（只 dry-run）
  - AC3 test_w20_s5_gitignore_unignores_plugin_native_agents_dir   —— 隔离 tmp git 仓真集成验 .gitignore 反排除生效 + 真 .gitignore 静态断言

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert X` + `assert Y` 全断言。
"""

import re
import subprocess
import textwrap
from pathlib import Path

import pytest

# ── 跨仓路径锚（W20-S5 载体在 marketplace 仓 · code-root 外）──
# code-root = skills/qiyi-aicoder-env/；本测试文件 = code-root/tests/W20-S5/<this>。
# MARKETPLACE_ROOT = git toplevel = ~/dev/qiyi-aicoder-plugins（plugin 根的上两级再上一级）。
#   tests/W20-S5/<file> → parents[0]=W20-S5 [1]=tests [2]=qiyi-aicoder-env(code-root)
#   [3]=skills [4]=qiyi-aicoder-env(plugin 根) [5]=source [6]=qiyi-aicoder-plugins(MARKETPLACE_ROOT)
MARKETPLACE_ROOT = Path(__file__).resolve().parents[6]
BUMP_SH = MARKETPLACE_ROOT / "scripts" / "bump.sh"
GITIGNORE = MARKETPLACE_ROOT / ".gitignore"

# SKILL 占位符在 bump.sh 中是 shell 变量 $SKILL（运行期展开）；白名单数组字面用 $SKILL。
AGENTS_PREFIX_LITERAL = "source/$SKILL/agents/"          # 白名单数组里的字面（含 $SKILL 未展开）
AGENTS_GIT_ADD_LITERAL = "./source/$SKILL/agents/"       # git add 行里的字面
GITIGNORE_UNIGNORE_DIR = "!source/*/agents/"             # .gitignore 反排除目录字面
GITIGNORE_UNIGNORE_TREE = "!source/*/agents/**"          # .gitignore 反排除整树字面

# 原三前缀（AC1 条 3：保留不动 · 扩展非重写）
ORIG_THREE_PREFIXES = [
    "source/$SKILL/skills/",
    "source/$SKILL/.claude-plugin/",
    ".claude-plugin/marketplace.json",
]


def _read_bump_sh() -> str:
    assert BUMP_SH.is_file(), f"bump.sh 不存在（载体在 marketplace 仓）: {BUMP_SH}"
    return BUMP_SH.read_text(encoding="utf-8")


def _read_gitignore() -> str:
    assert GITIGNORE.is_file(), f".gitignore 不存在（载体在 marketplace 仓根）: {GITIGNORE}"
    return GITIGNORE.read_text(encoding="utf-8")


def _extract_whitelist_array_block(bump_src: str) -> str:
    """从真 bump.sh 抠出 WHITELIST_PREFIXES=( ... ) 数组定义块（含括号内全部前缀字面）。

    锚 contract api_schemas.bump_publish_whitelist：变量名沿用现状 WHITELIST_PREFIXES。
    抠真文件的真数组定义，断言基于真 bump.sh 内容（非复刻）。
    """
    m = re.search(r"WHITELIST_PREFIXES=\((.*?)\)", bump_src, re.DOTALL)
    assert m is not None, "bump.sh 未找到 WHITELIST_PREFIXES=( ... ) 数组定义"
    return m.group(1)


def _extract_git_add_command_lines(bump_src: str) -> str:
    """从真 bump.sh 抠出全部 Step 2 的 `git add ...` 真命令行（行首锚 · 非 echo 计划行）拼接返回。

    bump.sh git add agents/ 可拆为「主行（skills/+.claude-plugin/+marketplace.json）」+「条件块内
    git add agents/」两条（agents/ 是可选组件·目录存在才 add·对无 agents/ 的 skill 健壮·见 bump.sh
    Step 2 注释）。故收集所有行首 `git add ` 命令行（排除 echo 字符串里的 git add·L89 计划行另算），
    断言 agents/ 出现在「真会执行的 git add 命令」集合里——不论它在主行还是条件块内。
    """
    lines = [
        line for line in bump_src.splitlines()
        if line.strip().startswith("git add ")
    ]
    assert lines, "bump.sh 未找到行首 `git add ` 真命令行（Step 2 git add）"
    return "\n".join(lines)


# ════════════════════════════════════════════════════════════════════════
# AC1 — bump.sh WHITELIST_PREFIXES 加 source/$SKILL/agents/ 前缀（3 独立 assert）
# ════════════════════════════════════════════════════════════════════════
def test_w20_s5_bump_whitelist_includes_agents_prefix():
    """AC1：白名单数组含 agents/ 前缀 + git add 行含 ./source/$SKILL/agents/ + 原三前缀保留不动。

    uat W20-S5 AC1 三独立断言（⛔ 禁 assert X or Y）：
      1. WHITELIST_PREFIXES 数组含 source/$SKILL/agents/ 前缀（白名单第四前缀）
      2. git add 行含 ./source/$SKILL/agents/（与白名单数组一致 · §4.4 步骤⑤）
      3. 原三前缀保留不动（扩展非重写 · 向后兼容）
    """
    bump_src = _read_bump_sh()
    array_block = _extract_whitelist_array_block(bump_src)
    git_add_lines = _extract_git_add_command_lines(bump_src)

    # 断言 1：白名单数组含 agents/ 第四前缀（基于真数组定义块·不被 git add 行/echo 行污染）
    assert AGENTS_PREFIX_LITERAL in array_block, (
        f"WHITELIST_PREFIXES 数组未含第四前缀 {AGENTS_PREFIX_LITERAL!r}；"
        f"实际数组块=\n{array_block}"
    )

    # 断言 2：真会执行的 git add 命令含 ./source/$SKILL/agents/（同步加·否则 agent 未 staged·半配套）
    assert AGENTS_GIT_ADD_LITERAL in git_add_lines, (
        f"git add 真命令未含 {AGENTS_GIT_ADD_LITERAL!r}；实际 git add 行集合=\n{git_add_lines}"
    )

    # 断言 3：原三前缀全部保留不动（扩展非重写·逐个独立 assert·禁 or 合并）
    assert ORIG_THREE_PREFIXES[0] in array_block, (
        f"原前缀 {ORIG_THREE_PREFIXES[0]!r} 丢失（扩展非重写违规）"
    )
    assert ORIG_THREE_PREFIXES[1] in array_block, (
        f"原前缀 {ORIG_THREE_PREFIXES[1]!r} 丢失（扩展非重写违规）"
    )
    assert ORIG_THREE_PREFIXES[2] in array_block, (
        f"原前缀 {ORIG_THREE_PREFIXES[2]!r} 丢失（扩展非重写违规）"
    )


# ════════════════════════════════════════════════════════════════════════
# AC2 — plugin 根 agents/sky-*.md 经 staged 白名单自检不被 abort 拦下（2 独立 assert）
#   只 dry-run · 绝不真 commit/push/tag：从真 bump.sh 抠出 WHITELIST_PREFIXES + 同构自检
#   循环，喂 mock STAGED 清单跑，断言无 VIOLATIONS（= 不 abort）。测的是真 bump.sh 的真
#   白名单内容 + 真匹配逻辑（case "$path" in "$prefix"*），不改 bump.sh、不进 --apply 真跑分支。
# ════════════════════════════════════════════════════════════════════════
def test_w20_s5_agents_path_passes_staged_whitelist_no_abort(tmp_path):
    """AC2：mock staged 含 source/$SKILL/agents/qiyi-planner.md → 真自检逻辑放行不 abort。

    uat W20-S5 AC2 两独立断言（⛔ 禁 assert X or Y）：
      1. source/$SKILL/agents/qiyi-planner.md 匹配白名单前缀（通过自检）
      2. staged 自检不 abort（exit 0 · 不拦下 · agent 随发布走）
    """
    bump_src = _read_bump_sh()
    array_block = _extract_whitelist_array_block(bump_src)

    # harness：复用真 bump.sh 的 WHITELIST_PREFIXES 数组定义（抠出来 eval）+ 真自检循环逻辑
    #   （与 bump.sh L122-148 同构：case "$path" in "$prefix"* 匹配 → 否则 VIOLATIONS → exit 1）。
    #   注意：bump.sh 白名单字面含 $SKILL → harness 先 export SKILL 再 eval 数组（运行期展开）。
    harness = textwrap.dedent(
        """\
        set -euo pipefail
        SKILL="qiyi-aicoder-env"
        WHITELIST_PREFIXES=(__ARRAY_BLOCK__)
        # mock staged 清单含 plugin 根 agents/ 路径（W20-S1 迁入位）
        STAGED="source/${SKILL}/agents/qiyi-planner.md
        source/${SKILL}/skills/SKILL.md
        .claude-plugin/marketplace.json"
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
                VIOLATIONS="${VIOLATIONS}    - ${path}"$'\\n'
            fi
        done <<< "$STAGED"
        if [ -n "$VIOLATIONS" ]; then
            echo "ABORT_VIOLATIONS:${VIOLATIONS}" >&2
            exit 1
        fi
        echo "OK_NO_ABORT"
        """
    ).replace("__ARRAY_BLOCK__", array_block)

    harness_path = tmp_path / "staged_whitelist_check.sh"
    harness_path.write_text(harness, encoding="utf-8")

    proc = subprocess.run(
        ["bash", str(harness_path)],
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
    )

    # 断言 1：agents/ 路径未出现在 violations（= 匹配到白名单前缀 · 通过自检）
    assert "source/qiyi-aicoder-env/agents/qiyi-planner.md" not in proc.stderr, (
        f"agents/ 路径被判为非标准组件（未匹配白名单前缀）；stderr={proc.stderr!r}"
    )

    # 断言 2：自检不 abort（exit 0 · 无 violation · stdout 标记放行）
    assert proc.returncode == 0, (
        f"staged 白名单自检 abort（exit {proc.returncode}）；stderr={proc.stderr!r}"
    )
    assert "OK_NO_ABORT" in proc.stdout, (
        f"自检未走到放行分支；stdout={proc.stdout!r} stderr={proc.stderr!r}"
    )


# ════════════════════════════════════════════════════════════════════════
# AC3 — .gitignore 加 !source/*/agents/ 反排除让 agents/ 进 git（真集成 · 3 独立 assert）
#   用隔离 tmp git 仓 fixture（git init + 写与 MARKETPLACE_ROOT 同构的反排除规则 + 造
#   source/x/agents/sky-foo.md）· 跑真 git check-ignore + git add --dry-run。
#   ⛔ 不依赖真仓 agents/ 文件状态（真仓 agents/ 是 untracked）。
#   断言 3 = 读真 MARKETPLACE_ROOT/.gitignore 静态断言含反排除字面。
# ════════════════════════════════════════════════════════════════════════
@pytest.fixture
def isolated_marketplace_repo(tmp_path):
    """隔离 tmp git 仓：用真 MARKETPLACE_ROOT/.gitignore 全文 + 造 agents/ 成品文件。

    ⚠️ 判别力关键（superpowers TDD 非恒绿）：fixture 直接复制**真** MARKETPLACE_ROOT/.gitignore
    全文到隔离仓（非硬编码镜像）——这样 check-ignore / add --dry-run 断言测的是真 .gitignore
    规则在 git 引擎下的真实行为：若真文件漏 !source/*/agents/ 反排除，断言 1/2 真红（绑真文件，
    非 fixture 自证）。隔离仓的意义仅是「不依赖真仓 agents/ 的 tracked/untracked 状态」（uat 要求
    «不依赖真仓 agents/ 文件状态»），用造的 source/x/agents/sky-foo.md 验规则对 untracked 新文件生效。
    """
    repo = tmp_path / "mp_repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True
    )
    subprocess.run(
        ["git", "config", "user.name", "tdd"], cwd=str(repo), check=True
    )

    # 复制真 MARKETPLACE_ROOT/.gitignore 全文（含 source/*/* 反排除段 + W20-S5 新增 agents/ 反排除）。
    # 用真文件 = 断言 1/2 绑真规则（真文件漏反排除则真红）·与断言 3 静态字面核对互为印证。
    (repo / ".gitignore").write_text(_read_gitignore(), encoding="utf-8")

    # 造 plugin 根 agents/ 成品文件（与真仓同构：source/<skill>/agents/sky-*.md·untracked 新文件）
    agents_dir = repo / "source" / "x" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "sky-foo.md").write_text(
        "---\nname: sky-foo\n---\nbody\n", encoding="utf-8"
    )
    return repo


def test_w20_s5_gitignore_unignores_plugin_native_agents_dir(isolated_marketplace_repo):
    """AC3：真集成验 .gitignore 反排除生效（git check-ignore 不命中 + git add --dry-run 不报 ignored）
    + 真 MARKETPLACE_ROOT/.gitignore 静态断言含 !source/*/agents/。

    uat W20-S5 AC3 三独立断言（⛔ 禁 assert X or Y）：
      1. git check-ignore source/x/agents/sky-foo.md 不再命中（exit≠0 · agents/ 不被忽略）
      2. git add --dry-run ./source/x/agents/ 不报 "ignored" 且不 exit 1（agents/ 可被 add）
      3. 真 MARKETPLACE_ROOT/.gitignore 含 !source/*/agents/ 反排除字面（grep 静态）
    """
    repo = isolated_marketplace_repo
    target = "source/x/agents/sky-foo.md"

    # 断言 1：git check-ignore 不再命中（exit≠0 = 文件不被任何 .gitignore 规则忽略）
    proc_check = subprocess.run(
        ["git", "check-ignore", target],
        capture_output=True,
        text=True,
        cwd=str(repo),
    )
    assert proc_check.returncode != 0, (
        f"git check-ignore 仍命中 {target}（反排除未生效·agents/ 被忽略）；"
        f"stdout={proc_check.stdout!r}"
    )

    # 断言 2a：git add --dry-run 不 exit 1（agents/ 可被 add）
    proc_add = subprocess.run(
        ["git", "add", "--dry-run", "./source/x/agents/"],
        capture_output=True,
        text=True,
        cwd=str(repo),
    )
    assert proc_add.returncode == 0, (
        f"git add --dry-run ./source/x/agents/ exit {proc_add.returncode}"
        f"（应 0·agents/ 可 add）；stderr={proc_add.stderr!r}"
    )
    # 断言 2b：git add --dry-run 输出不含 "ignored"（无 "paths are ignored by .gitignore"）
    combined_add_output = proc_add.stdout + proc_add.stderr
    assert "ignored" not in combined_add_output, (
        f"git add --dry-run 报 ignored（agents/ 仍被忽略）；输出={combined_add_output!r}"
    )

    # 断言 3：真 MARKETPLACE_ROOT/.gitignore 静态断言含反排除字面（与隔离仓规则一致性兜底）
    gitignore_src = _read_gitignore()
    assert GITIGNORE_UNIGNORE_DIR in gitignore_src, (
        f"真 .gitignore 未含反排除目录字面 {GITIGNORE_UNIGNORE_DIR!r}：{GITIGNORE}"
    )
    assert GITIGNORE_UNIGNORE_TREE in gitignore_src, (
        f"真 .gitignore 未含反排除整树字面 {GITIGNORE_UNIGNORE_TREE!r}：{GITIGNORE}"
    )
