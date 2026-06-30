"""W27-S2 — 小修批：orch-scaffold.sh 一次修齐（code-root 探测 / 项目根守卫 / usage heredoc /
--mark-shipped / gate-all 落 JSON / Deployer 提示词一行）。

机械绑 dev/W27/contract.yaml W27-S2-DP1~DP6 + AC-S2-1~5 + uat/W27-S2.md。
权威源：RFC v0.7 §1.4（治 backlog「run_gate 自举没传 --code-root 致 gate-all 假 needs_ceo」+
W26 P22/DR4 状态机推进 + M6 verdict 留痕）。

⛔ 铁律：禁 assert X or Y；bash 脚本行为用 subprocess 真跑断言（非只 grep 源码）。
隔离：所有写动作在 tmp 项目根（cwd=tmp）·fake gate 用于「验传参」场景·真 gate 用于
--mark-shipped 真推进场景（写 tmp 的 sprint-status.yaml·不碰仓内）。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SCAFFOLD = SKILL_ROOT / "scripts" / "orch-scaffold.sh"

FAKE_GATE_ECHO_ARGS = """#!/usr/bin/env python3
import json, sys
print(json.dumps({"decision": "approved", "argv": sys.argv[1:]}))
"""


def _run(args: list, cwd: Path, script: Path = SCAFFOLD,
         extra_env: dict = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("ORCH_CODE_ROOT", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(["bash", str(script), *args],
                          capture_output=True, text=True, timeout=120,
                          cwd=str(cwd), env=env)


def _make_project_root(tmp_path: Path, name: str = "proj") -> Path:
    """造过守卫的 tmp 项目根（含 dev/）。"""
    root = tmp_path / name
    (root / "dev").mkdir(parents=True)
    return root


def _copy_scaffold_with_fake_gate(tmp_path: Path) -> Path:
    """复制 orch-scaffold.sh 进 tmp skill 结构 + 放 fake gate（echo argv·验传参不真跑门禁）。

    脚本以 BASH_SOURCE 推 SKILL_ROOT → GATE=$SKILL_ROOT/templates/ship-gate/qiyi-ship-gate.py·
    复制保持相对结构即可让脚本用 fake gate。
    """
    skroot = tmp_path / "fake-skill"
    (skroot / "scripts").mkdir(parents=True)
    (skroot / "templates" / "ship-gate").mkdir(parents=True)
    shutil.copy2(SCAFFOLD, skroot / "scripts" / "orch-scaffold.sh")
    fake_gate = skroot / "templates" / "ship-gate" / "qiyi-ship-gate.py"
    fake_gate.write_text(FAKE_GATE_ECHO_ARGS, encoding="utf-8")
    return skroot / "scripts" / "orch-scaffold.sh"


# ═════════════ AC-S2-1：DP1 run_gate code-root 探测 + 显式覆盖 ═════════════

def test_orch_scaffold_code_root_probe(tmp_path):
    """AC-S2-1：验 run_gate code-root 探测——存在 skills/qiyi-aicoder-env/ 即传 --code-root +
    显式覆盖参数生效（独立断言探测传参 + 覆盖优先·禁 or）。"""
    script = _copy_scaffold_with_fake_gate(tmp_path)
    root = _make_project_root(tmp_path)
    (root / "skills" / "qiyi-aicoder-env").mkdir(parents=True)

    # ── 断言 1（探测传参）：存在 skills/qiyi-aicoder-env/ → --gate 自动传 --code-root ──
    r = _run(["W99", "--gate", "W99-S1"], cwd=root, script=script)
    assert r.returncode == 0, f"--gate 应跑通 fake gate·stderr={r.stderr}"
    payload = json.loads(r.stdout.splitlines()[-1])
    argv = payload["argv"]
    assert "--code-root" in argv, (
        "DP1：存在 skills/qiyi-aicoder-env/ 时 run_gate 必须自动传 --code-root"
        "（治 gate-all 假 needs_ceo backlog）")
    code_root_val = argv[argv.index("--code-root") + 1]
    assert code_root_val == "skills/qiyi-aicoder-env", (
        f"DP1：探测值应为 skills/qiyi-aicoder-env·实得 {code_root_val!r}")

    # ── 断言 2（显式覆盖优先）：ORCH_CODE_ROOT 显式给定 → 用显式值 ──
    r2 = _run(["W99", "--gate", "W99-S1"], cwd=root, script=script,
              extra_env={"ORCH_CODE_ROOT": "custom/code-root"})
    payload2 = json.loads(r2.stdout.splitlines()[-1])
    argv2 = payload2["argv"]
    assert "--code-root" in argv2, "DP1：显式覆盖场景也应传 --code-root"
    assert argv2[argv2.index("--code-root") + 1] == "custom/code-root", (
        "DP1：显式 ORCH_CODE_ROOT 必须优先于探测值（允许显式覆盖）")


def test_orch_scaffold_code_root_probe_negative(tmp_path):
    """DP1 反向：无 skills/qiyi-aicoder-env/ 且无显式覆盖 → 不传 --code-root
    （维持 gate 自身解析·不硬塞不存在路径）（独立断言）。"""
    script = _copy_scaffold_with_fake_gate(tmp_path)
    root = _make_project_root(tmp_path)  # 无 skills/qiyi-aicoder-env/

    r = _run(["W99", "--gate", "W99-S1"], cwd=root, script=script)
    payload = json.loads(r.stdout.splitlines()[-1])
    assert "--code-root" not in payload["argv"], (
        "DP1：无 skills/qiyi-aicoder-env/ 时不得硬塞 --code-root（探测条件=目录存在）")


# ═════════════ AC-S2-2：DP2 项目根守卫 ═════════════

def test_orch_scaffold_project_root_guard(tmp_path):
    """AC-S2-2：验项目根守卫——cwd 不含 dev/ 且不含 .claude-plugin/ 且不含
    DEV-REPO-MARKER.md 时拒绝（非 0 退出）+ 提示 cd 文案；任一存在即放行
    （逐项独立断言·禁 or）。"""
    # ── 拒绝场景：三判据全缺 ──
    bare = tmp_path / "bare"
    bare.mkdir()
    r = _run(["W99", "W99-S1"], cwd=bare)
    assert r.returncode != 0, "DP2：cwd 三判据全缺必须拒绝（非 0 退出·守卫显式拒绝）"
    assert "cd" in r.stderr, "DP2：拒绝时必须提示 cd 到项目根（stderr 提示文案）"

    # ── 放行场景 1：含 dev/ ──
    p1 = tmp_path / "p1"
    (p1 / "dev").mkdir(parents=True)
    r1 = _run(["W99", "W99-S1"], cwd=p1)
    assert r1.returncode == 0, f"DP2：含 dev/ 应放行（建骨架成功）·stderr={r1.stderr}"
    assert (p1 / "dev" / "W99" / "subagent-share" / "W99-S1").is_dir(), (
        "DP2：放行后建骨架真生效")

    # ── 放行场景 2：含 .claude-plugin/ ──
    p2 = tmp_path / "p2"
    (p2 / ".claude-plugin").mkdir(parents=True)
    r2 = _run(["W99", "W99-S1"], cwd=p2)
    assert r2.returncode == 0, f"DP2：含 .claude-plugin/ 应放行·stderr={r2.stderr}"

    # ── 放行场景 3：含 DEV-REPO-MARKER.md ──
    p3 = tmp_path / "p3"
    p3.mkdir()
    (p3 / "DEV-REPO-MARKER.md").write_text("marker\n", encoding="utf-8")
    r3 = _run(["W99", "W99-S1"], cwd=p3)
    assert r3.returncode == 0, f"DP2：含 DEV-REPO-MARKER.md 应放行·stderr={r3.stderr}"


# ═════════════ AC-S2-3：DP3 缺参报 usage（heredoc）═════════════

def test_orch_scaffold_usage_on_missing_args(tmp_path):
    """AC-S2-3：验缺参打印 usage（heredoc 版）+ 非 0 退出（独立断言 usage 输出 + 退出码）。"""
    root = _make_project_root(tmp_path)

    # ── 断言 1：无参 → 非 0 退出 ──
    r = _run([], cwd=root)
    assert r.returncode != 0, "DP3：缺参必须非 0 退出"
    # ── 断言 2：打印 usage（用法文本可见）──
    combined = r.stdout + r.stderr
    assert "用法" in combined, "DP3：缺参必须打印 usage（含「用法」文本）"
    assert "--mark-shipped" in combined, (
        "DP3：usage 应列出 --mark-shipped 新子命令（usage 与实际子命令同步）")
    # ── 断言 3（usage 完整性·行为断言）：usage 输出必须完整列出全部子命令 ──
    #   triage 改写：原「assert "cat <<" in src」源码子串断言被门禁 check_c 真拦
    #   （shallow_source_substring）——sed 行号截取版的真危害 = 行号漂移致 usage 内容
    #   缺漏/错文案·治根 = 直接行为断言 usage 输出覆盖全部子命令（缺漏即红）·
    #   实现方式（heredoc vs 其他）还给代码自由度。
    assert "--stories" in combined, "DP3：usage 应列出 --stories 批量建骨架"
    assert "--gate <story>" in combined, "DP3：usage 应列出 --gate 单 Story 门禁用法"
    assert "--gate-all" in combined, "DP3：usage 应列出 --gate-all 批量门禁"
    assert "--dispatch-template" in combined, "DP3：usage 应列出 --dispatch-template 模板打印"

    # ── 断言 4：只给 W 缺 story/子命令 → 也报 usage + 非 0 ──
    r2 = _run(["W99"], cwd=root)
    assert r2.returncode != 0, "DP3：只给 W 缺 story 也必须非 0 退出"
    combined2 = r2.stdout + r2.stderr
    assert "用法" in combined2, "DP3：缺 story 也应打印 usage"


# ═════════════ AC-S2-4：DP4 --mark-shipped 接 advance_sprint_status ═════════════

SPRINT_STATUS_YAML = """# sprint-status — 测试样张
stories:
  - id: W99-S1
    status: planned
  - id: W99-S2
    status: planned
"""


def test_orch_scaffold_mark_shipped(tmp_path):
    """AC-S2-4：验 --mark-shipped <story> 子命令接 advance_sprint_status——跑后
    sprint-status.yaml 该 story 状态推 shipped（独立断言子命令存在 + 状态真推进·禁 or）。"""
    root = _make_project_root(tmp_path)
    sprint = root / "dev" / "W99" / "sprint-status.yaml"
    sprint.parent.mkdir(parents=True, exist_ok=True)
    sprint.write_text(SPRINT_STATUS_YAML, encoding="utf-8")

    # 用真实脚本（真 gate 的 advance_sprint_status 真函数·写 tmp 的 sprint-status）
    r = _run(["W99", "--mark-shipped", "W99-S1"], cwd=root)

    # ── 断言 1：子命令存在且跑通（非「未知子命令」路径）──
    assert r.returncode == 0, (
        f"DP4：--mark-shipped 子命令应存在且推进成功·rc={r.returncode} "
        f"stdout={r.stdout!r} stderr={r.stderr!r}")
    # ── 断言 2：目标 story 状态真推 shipped ──
    text = sprint.read_text(encoding="utf-8")
    lines = text.splitlines()
    s1_idx = next(i for i, l in enumerate(lines) if "W99-S1" in l)
    assert "shipped" in lines[s1_idx + 1], (
        f"DP4：W99-S1 status 必须真推 shipped（ship-gate advance_sprint_status 接线）·"
        f"实得 {lines[s1_idx + 1]!r}")
    # ── 断言 3：其它 story 状态不动（per-story 精确推进）──
    s2_idx = next(i for i, l in enumerate(lines) if "W99-S2" in l)
    assert "planned" in lines[s2_idx + 1], (
        "DP4：未指定 story（W99-S2）状态必须保持 planned（只推目标 story）")


def test_orch_scaffold_mark_shipped_missing_sprint_fails(tmp_path):
    """DP4 fail-soft 边界：缺 sprint-status.yaml → 非 0 退出 + 可读提示（不静默假成功）。"""
    root = _make_project_root(tmp_path)
    r = _run(["W99", "--mark-shipped", "W99-S1"], cwd=root)
    assert r.returncode != 0, (
        "DP4：缺 sprint-status.yaml 时 --mark-shipped 必须非 0（推进失败不静默假成功）")


# ═════════════ AC-S2-5：DP6 gate-all 门禁 JSON 自动落盘 ═════════════

def test_orch_scaffold_gate_all_persists_json(tmp_path):
    """AC-S2-5：验 gate-all 每 story 门禁 JSON 自动落 dev/{W}/subagent-share/{story}/
    evaluator/evidence/（M6·独立断言文件落位 + 内容为门禁 JSON）。"""
    script = _copy_scaffold_with_fake_gate(tmp_path)
    root = _make_project_root(tmp_path)

    r = _run(["W99", "--gate-all", "W99-S1,W99-S2"], cwd=root, script=script)
    assert r.returncode == 0, f"gate-all 应跑通（fake gate approved）·stderr={r.stderr}"

    for story in ("W99-S1", "W99-S2"):
        evid_dir = root / "dev" / "W99" / "subagent-share" / story / "evaluator" / "evidence"
        json_files = sorted(evid_dir.glob("*.json")) if evid_dir.is_dir() else []
        # ── 断言 1：门禁 JSON 文件落位 ──
        assert json_files, (
            f"DP6/M6：{story} 门禁 JSON 必须自动落 dev/W99/subagent-share/{story}/"
            f"evaluator/evidence/（治 W26 verdict 漏落执行漏）")
        # ── 断言 2：内容为门禁 JSON（decision 字段可解析）──
        payload = json.loads(json_files[0].read_text(encoding="utf-8"))
        assert "decision" in payload, (
            f"DP6/M6：{story} 落盘内容必须是门禁 JSON（含 decision 字段）")


# ═════════════ DP5：qiyi-deployer.md ship 步骤加一行（提示词侧接线）═════════════

def test_deployer_prompt_mark_shipped_step():
    """DP5：qiyi-deployer.md ship 步骤含「ship 后跑 orch-scaffold --mark-shipped 推
    sprint-status」一行（提示词侧接线·独立断言两要素）。"""
    text = (SKILL_ROOT / "templates" / "agents" / "qiyi-deployer.md").read_text(encoding="utf-8")
    assert "--mark-shipped" in text, (
        "DP5：qiyi-deployer.md 必须含 --mark-shipped 步骤（ship 后推 sprint-status）")
    assert "sprint-status" in text, (
        "DP5：步骤须点明推 sprint-status（状态机推进语义·W26 P22/DR4 兑现）")


# ═════════════ round2 #C：W↔story 前缀一致性校验（错位显式拒绝）═════════════

def test_orch_scaffold_w_story_prefix_mismatch_rejected(tmp_path):
    """round2 #C（triage medium）：`orch-scaffold.sh W27 --gate W26-S1` 这类 W↔story
    前缀错位原静默接受 → 工件落错 W 目录；改 story 必须以 "$W-" 开头·错位非 0 拒绝 +
    错误提示带两值（逐项独立断言·禁 or）。"""
    script = _copy_scaffold_with_fake_gate(tmp_path)
    root = _make_project_root(tmp_path)

    # ── 场景 1：--gate 错位（triage 原例）→ 非 0 + 提示两值 ──
    r = _run(["W27", "--gate", "W26-S1"], cwd=root, script=script)
    assert r.returncode != 0, "#C：--gate W↔story 前缀错位必须非 0 拒绝（原静默接受）"
    assert "W27" in r.stderr, "#C：错误提示必须带 W 值（让用户一眼看清两值哪错）"
    assert "W26-S1" in r.stderr, "#C：错误提示必须带 story 值"

    # ── 场景 2：建骨架错位 → 拒绝且错位目录零残留 ──
    r2 = _run(["W27", "W26-S1"], cwd=root, script=script)
    assert r2.returncode != 0, "#C：建骨架前缀错位必须非 0 拒绝"
    assert not (root / "dev" / "W27" / "subagent-share" / "W26-S1").exists(), (
        "#C：拒绝后绝不在错位目录建骨架（dev/W27/ 下不得出现 W26-S1 工件）")

    # ── 场景 3：--gate-all 列表含错位项 → 拒绝且 evidence 错位目录零残留 ──
    r3 = _run(["W27", "--gate-all", "W26-S1"], cwd=root, script=script)
    assert r3.returncode != 0, "#C：--gate-all 含错位 story 必须非 0 拒绝"
    assert not (root / "dev" / "W27" / "subagent-share" / "W26-S1").exists(), (
        "#C：gate-all 拒绝须在 mkdir evidence 前（错位目录零残留）")

    # ── 场景 4：--mark-shipped 错位 → 以「前缀错位」拒绝（非「缺 sprint-status」兜底错）──
    r4 = _run(["W27", "--mark-shipped", "W26-S1"], cwd=root, script=script)
    assert r4.returncode != 0, "#C：--mark-shipped 前缀错位必须非 0 拒绝（防推错 W 的状态）"
    assert "前缀错位" in r4.stderr, (
        "#C：--mark-shipped 错位须报「前缀错位」（校验先于读 sprint-status·"
        "非缺文件兜底错误冒充）")

    # ── 场景 5（反向）：前缀一致照常放行 ──
    r5 = _run(["W27", "W27-S1"], cwd=root, script=script)
    assert r5.returncode == 0, f"#C：前缀一致必须照常放行·stderr={r5.stderr}"
    assert (root / "dev" / "W27" / "subagent-share" / "W27-S1").is_dir(), (
        "#C：放行后骨架照常建（校验不误伤正常路径）")


# ═════════════ round2 #E：业务仓首次使用死路提示 ═════════════

def test_orch_scaffold_guard_first_use_guidance(tmp_path):
    """round2 #E（triage low）：新业务仓项目根三判据全缺被拒时·原提示「请先 cd 到项目根」
    是死路（cd 了也仍三判据全缺）——拒绝文案必须补首次使用引导（mkdir dev 后重跑）
    （逐项独立断言·禁 or）。"""
    bare = tmp_path / "bare-biz"
    bare.mkdir()
    r = _run(["W99", "W99-S1"], cwd=bare)

    assert r.returncode != 0, "#E：三判据全缺仍必须拒绝（引导不放水守卫）"
    assert "mkdir dev" in r.stderr, (
        "#E：拒绝文案必须给可执行出路（业务仓首次使用：项目根 mkdir dev 后重跑）")
    assert "首次使用" in r.stderr, (
        "#E：拒绝文案必须点明「首次使用」场景（与「跑错目录」场景区分·原提示是死路）")
