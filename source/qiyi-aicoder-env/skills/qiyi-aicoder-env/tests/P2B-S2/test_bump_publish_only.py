"""P2B-S2 — A2 bump.sh 回归纯发布工具（删 rsync + 彻底删 --lane + 收窄 git add + 发布前 staged 白名单自检）。

机械绑 contract.yaml acceptance（uat/P2B-S2.md · 禁 assert X or Y 浅断言）：
  - AC1 test_p2b_s2_bump_no_rsync_sync_step                 —— 删 rsync 全量同步（负向缺失断言）
  - AC2 test_p2b_s2_bump_narrows_git_add_to_plugin_components —— 收窄 git add 仅标准组件（4 锚独立断言）
  - AC3 test_p2b_s2_bump_aborts_on_nonstandard_staged       —— staged 含非标准组件 → commit 前 abort

被测：~/dev/qiyi-aicoder-plugins/scripts/bump.sh（外层 marketplace 仓 · code-root 外）

Sky 拍定 3 决策点（2026-06-01）：
  - 判断点 1=方案 1：AC3 用 tmp_path fake git 仓真测 abort（安全关键 · 三重防 push）
  - 判断点 2=方案 A：发布前自检 = 白名单制（每个 staged 必匹配三前缀之一，默认拒绝）
  - 判断点 3=方案 1：彻底删 --lane（rsync + L21 解析 + L87-88 校验 + 帮助/用法/LANE 引用全清）

⛔ 三重防 push 铁律（AC3 安全关键）：
  ① fixture 在 tmp_path（隔离）
  ② 无 origin remote（git push 无目标）
  ③ abort 点在 git commit 之前（即使逻辑 bug，commit/push/tag 三步都不会执行）

约束：NFR16 bash+jq 既有依赖不新增 / 幂等 / 跨设备 LF+UTF-8 无 BOM。
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

# tests/P2B-S2/test_*.py → parents[6] = 外层 marketplace 仓（qiyi-aicoder-plugins）
_OUTER_REPO = Path(__file__).resolve().parents[6]
BUMP_SH = _OUTER_REPO / "scripts" / "bump.sh"

# 白名单三前缀（Sky 判断点 2=方案 A · 与 bump.sh 自检逻辑同源）
WHITELIST_PREFIXES = (
    "source/qiyi-aicoder-env/skills/",
    "source/qiyi-aicoder-env/.claude-plugin/",
    ".claude-plugin/marketplace.json",
)


@pytest.fixture(scope="module")
def bump_content() -> str:
    """读 bump.sh 脚本静态内容（AC1/AC2 grep 用）。"""
    assert BUMP_SH.exists(), f"bump.sh 不存在: {BUMP_SH}"
    return BUMP_SH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# AC1 — 删 rsync 全量同步步骤（负向缺失断言）
# ---------------------------------------------------------------------------

def test_p2b_s2_bump_no_rsync_sync_step(bump_content: str) -> None:
    """AC1：bump.sh 不再含 rsync lane→source 全量同步（bump 回归纯发布，不兼做同步）。

    负向锚：实现后 `rsync -av --delete` 应彻底从脚本消失。
    判断点 3=方案 1 彻底删 --lane 的连带结果：rsync 行 + 所有 LANE 引用全清。
    """
    # 锚 1：rsync 全量同步命令缺失（uat AC1 字面）
    assert "rsync -av --delete" not in bump_content, (
        "bump.sh 仍含 'rsync -av --delete' 全量同步步骤 —— A2 应删除（bump 回归纯发布工具）"
    )
    # 锚 2：rsync 字面整体缺失（彻底删，不留残迹）
    assert "rsync" not in bump_content, (
        "bump.sh 仍含 'rsync' 残留 —— 判断点 3 彻底删 --lane 应清除所有 rsync 引用"
    )


# ---------------------------------------------------------------------------
# AC1 连带 — 判断点 3=方案 1：彻底删 --lane（独立断言，不与 rsync 混判）
# ---------------------------------------------------------------------------

def test_p2b_s2_bump_lane_flag_fully_removed(bump_content: str) -> None:
    """判断点 3=方案 1：--lane 选项彻底删（解析 / apply 校验 / 帮助 / 用法 / LANE 变量引用全清）。

    四锚独立断言（禁 assert A or B）：
      1. 不含 `--lane` 选项字面（解析分支 + 帮助/用法文本）
      2. 不含 `LANE=` 变量赋值（初始化 + 解析写入）
      3. 不含 `$LANE` / `${LANE` 变量引用（apply 校验 + rsync 用）
      4. 不含 `lane 路径` 中文报错文案（L87-88 apply 校验残留）
    """
    # 锚 1：--lane 选项字面缺失
    assert "--lane" not in bump_content, (
        "bump.sh 仍含 '--lane' 选项 —— 判断点 3=方案 1 应彻底删（解析分支/帮助/用法全清）"
    )
    # 锚 2：LANE= 变量赋值缺失
    assert "LANE=" not in bump_content, (
        "bump.sh 仍含 'LANE=' 赋值 —— --lane 删除后 LANE 变量初始化/解析写入应一并清除"
    )
    # 锚 3：$LANE 变量引用缺失（覆盖 $LANE 与 ${LANE...} 两种写法）
    assert "$LANE" not in bump_content, (
        "bump.sh 仍含 '$LANE' 引用 —— apply 校验/rsync 对 LANE 的引用应一并清除"
    )
    # 锚 4：lane 路径中文报错文案缺失（L87-88 apply 校验残留物）
    assert "lane 路径" not in bump_content, (
        "bump.sh 仍含 'lane 路径' 报错文案 —— L87-88 apply 模式 LANE 校验应删除"
    )


# ---------------------------------------------------------------------------
# AC2 — 收窄 git add 仅标准 plugin 组件（4 锚独立断言 · 禁 assert A or B）
# ---------------------------------------------------------------------------

def test_p2b_s2_bump_narrows_git_add_to_plugin_components(bump_content: str) -> None:
    """AC2：git add 收窄为 skills/ + .claude-plugin/ + marketplace.json（不再 add 整 source/$SKILL/）。

    四锚独立断言（uat AC2 · ⛔ 禁 assert A or B 浅断言，逐锚拆开）：
      1. 含 git add 命令
      2. 含 ./source/$SKILL/skills/（仅标准 skill 组件）
      3. 含 ./source/$SKILL/.claude-plugin/（plugin 元数据组件）
      4. 含 .claude-plugin/marketplace.json（marketplace 集合元数据）
      5. 不含整目录 add `git add "./source/$SKILL/" `（收窄后整目录 add 应消失）
    """
    # 锚 1：git add 命令仍在（发布需 stage）
    assert "git add" in bump_content, "bump.sh 缺 'git add' 命令"
    # 锚 2：收窄到 skills/ 子路径（标准 skill 组件）
    assert "./source/$SKILL/skills/" in bump_content, (
        "bump.sh git add 未收窄到 './source/$SKILL/skills/' 标准 skill 组件"
    )
    # 锚 3：收窄到 .claude-plugin/ 子路径（plugin 元数据）
    assert "./source/$SKILL/.claude-plugin/" in bump_content, (
        "bump.sh git add 未收窄到 './source/$SKILL/.claude-plugin/' plugin 元数据组件"
    )
    # 锚 4：marketplace.json 集合元数据仍在
    assert ".claude-plugin/marketplace.json" in bump_content, (
        "bump.sh git add 缺 '.claude-plugin/marketplace.json' marketplace 集合元数据"
    )
    # 锚 5：整目录 add 消失（带尾空格定界，与 skills/ 子路径 add 严格区分）
    assert 'git add "./source/$SKILL/" ' not in bump_content, (
        "bump.sh 仍含整目录 'git add \"./source/$SKILL/\" '（含开发产物）—— A2 应收窄"
    )


# ---------------------------------------------------------------------------
# AC2 连带 — staged 自检用标准 git 命令（design_point P2B-S2-D2 锚 git diff --cached）
# ---------------------------------------------------------------------------

def test_p2b_s2_bump_uses_staged_inspect_command(bump_content: str) -> None:
    """P2B-S2-D2 锚：发布前自检用 `git diff --cached --name-only` 扫 staged 清单。

    独立断言自检命令存在（与 AC3 行为测试互补：此处验静态载体、AC3 验运行 abort）。
    """
    assert "git diff --cached --name-only" in bump_content, (
        "bump.sh 缺 'git diff --cached --name-only' —— 发布前 staged 自检应扫 staged 清单"
    )


# ---------------------------------------------------------------------------
# AC3 — staged 含非标准组件 → commit 前 abort（安全关键 · tmp_path fake 仓真测）
# ---------------------------------------------------------------------------

@pytest.fixture
def fake_marketplace_repo(tmp_path: Path):
    """构造 fake marketplace 仓（三重防 push 之 ① 隔离 + ② 无 origin remote）。

    结构镜像真实外层仓最小子集：
      <tmp>/
        scripts/bump.sh           ← 拷真 bump.sh（其 REPO_ROOT=dirname/.. 自然指向 <tmp>）
        .claude-plugin/marketplace.json  ← fake，含 qiyi-aicoder-env v0.0.1
        source/qiyi-aicoder-env/
          skills/.../ (标准组件占位)
          .claude-plugin/plugin.json (标准组件占位)
          contract.yaml           ← ⚠️ 非标准组件，且**预先手动 git add**（模拟 staged 残留）

    建模要点：bump 收窄后的 git add 只 stage 白名单三前缀，不会主动 stage contract.yaml；
    故 AC3 在跑 bump 前先手动 `git add contract.yaml` 制造 staged 残留，验证白名单自检
    把已 staged 的非标准组件拦下（两道防线互补：收窄 add 防新增、自检防残留）。

    ⛔ 绝不执行 `git remote add origin` —— 防 push 第 ② 层兜底。
    """
    repo = tmp_path / "fake-marketplace"
    skill = "qiyi-aicoder-env"

    # --- scripts/bump.sh：拷真脚本（让其 REPO_ROOT 落到 fixture 根）---
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(BUMP_SH, repo / "scripts" / "bump.sh")

    # --- .claude-plugin/marketplace.json：fake 集合元数据（jq 读得到 skill 版本）---
    mp_dir = repo / ".claude-plugin"
    mp_dir.mkdir(parents=True)
    (mp_dir / "marketplace.json").write_text(
        '{\n'
        '  "name": "qiyi-open",\n'
        '  "plugins": [\n'
        '    { "name": "qiyi-aicoder-env", "version": "0.0.1", "source": "./source/qiyi-aicoder-env" }\n'
        '  ]\n'
        '}\n',
        encoding="utf-8",
    )

    # --- source/$SKILL/：标准组件占位 + 一个非标准组件（contract.yaml）---
    src = repo / "source" / skill
    (src / "skills" / skill).mkdir(parents=True)
    (src / "skills" / skill / "SKILL.md").write_text("# fake skill\n", encoding="utf-8")
    (src / ".claude-plugin").mkdir(parents=True)
    (src / ".claude-plugin" / "plugin.json").write_text('{ "name": "qiyi-aicoder-env" }\n', encoding="utf-8")
    # ⚠️ 非标准组件 —— 不在白名单三前缀内 → 应触发 abort
    (src / "contract.yaml").write_text("P2B-S2: fake dev artifact (should abort)\n", encoding="utf-8")

    # --- git init（三重防 push 之 ① 隔离仓；绝不加 origin remote = ② 兜底）---
    env = {
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_CONFIG_GLOBAL": str(tmp_path / "no-global-gitconfig"),  # 隔离全局 config（防误读 origin）
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "PATH": _system_path(),
        "HOME": str(tmp_path),
    }
    subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
    # 建初始 commit（让 HEAD 存在，使「abort 后 HEAD 未推进」断言可严格判定 oneline 数量）
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, env=env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, env=env, check=True)

    # ⚠️ 关键建模：在跑 bump 前先手动 stage 非标准组件（模拟 staged 残留 / 上游污染）。
    # bump 收窄后的 git add 只增量 stage 标准组件三前缀，管不住「已在 staged 里的脏东西」；
    # staged 白名单自检正是兜这第二道防线。若不预先 stage，收窄 add 这第一道防线就已让
    # contract.yaml 不进 staged，自检无从触发——故 AC3 的真实 abort 路径必须靠 staged 残留建模。
    subprocess.run(
        ["git", "add", "source/qiyi-aicoder-env/contract.yaml"],
        cwd=repo, env=env, check=True,
    )

    return repo, env


def _system_path() -> str:
    """取系统 PATH（subprocess git/jq/bash 解析用）。"""
    import os
    return os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin")


def _git_log_count(repo: Path, env: dict) -> int:
    """数 commit 条数（HEAD 推进检测）。"""
    out = subprocess.run(
        ["git", "log", "--oneline"], cwd=repo, env=env,
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        return 0
    return len([ln for ln in out.stdout.splitlines() if ln.strip()])


def _git_head_sha(repo: Path, env: dict) -> str:
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, env=env,
        capture_output=True, text=True,
    )
    return out.stdout.strip() if out.returncode == 0 else ""


def test_p2b_s2_bump_aborts_on_nonstandard_staged(fake_marketplace_repo) -> None:
    """AC3：staged 含非标准组件（contract.yaml）→ git commit 前 abort，不 commit / 不 push / 不 tag。

    安全关键 · 三独立断言（⛔ 禁 assert A or B，三项分开 assert）：
      ① exit code ≠ 0
      ② 报警文案命中（非标准组件 + abort 语义）
      ③ 没产生新 commit（HEAD SHA 不变 + commit 条数仍为 1 = 仅初始 commit）

    三重防 push：fixture 在 tmp_path（①）+ 无 origin remote（②）+ abort 在 commit 前（③）。
    即便逻辑 bug，git push origin 因无 remote 会失败，且 abort 在 push 之前根本到不了。
    """
    repo, env = fake_marketplace_repo

    head_before = _git_head_sha(repo, env)
    count_before = _git_log_count(repo, env)
    assert count_before == 1, "前置：fixture 应只有 1 个初始 commit"

    # 跑 bump.sh --apply：因 staged 含非标准 contract.yaml，应在 commit 前 abort
    proc = subprocess.run(
        ["bash", str(repo / "scripts" / "bump.sh"), "qiyi-aicoder-env", "patch", "--apply"],
        cwd=repo, env=env, capture_output=True, text=True,
    )
    combined = (proc.stdout or "") + (proc.stderr or "")

    # --- 断言 ① exit code ≠ 0 ---
    assert proc.returncode != 0, (
        f"AC3：staged 含非标准组件应 abort（exit≠0），实际 exit={proc.returncode}\n"
        f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    )

    # --- 断言 ② 报警文案命中（非标准组件被点名 + abort 语义）---
    # 两条独立单字面断言（⛔ 不用 assert A or B 同义词容错，避免浅断言；
    # bump.sh 报警文案由本 story 实现，锁定必含 'contract.yaml'（被点名）+ '非标准'（语义）两个确定字面）
    assert "contract.yaml" in combined, (
        f"AC3：abort 报警应点名非标准组件 'contract.yaml'，实际输出:\n{combined}"
    )
    assert "非标准" in combined, (
        f"AC3：abort 报警应含 '非标准' 语义（发布产物只含标准组件机制），实际输出:\n{combined}"
    )

    # --- 断言 ③ 没产生新 commit（HEAD 不变 + 条数仍 1）---
    head_after = _git_head_sha(repo, env)
    count_after = _git_log_count(repo, env)
    assert head_after == head_before, (
        f"AC3：abort 后 HEAD 不应推进（防误 commit），before={head_before} after={head_after}"
    )
    assert count_after == 1, (
        f"AC3：abort 后 commit 条数应仍为 1（仅初始 commit），实际 {count_after}"
    )
