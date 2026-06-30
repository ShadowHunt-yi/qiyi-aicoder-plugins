"""W27-S5 — 工件可见性统一：.rfc-approved→rfc-approved.ini + .planner-done→planner-done.ini。

机械绑 contract.yaml design_points::W27-S5-DP1/DP2/DP6/DP7（planner-done.ini 写入方主载体 +
代码消费方双认 / rfc-approved.ini heal 侧 + gate 侧双认）+ uat/W27-S5.md AC-S5-1/AC-S5-5。

改名类契约（W23 成熟模式·DR8=A）三路全测：
  ① 新名命中（rfc-approved.ini / planner-done.ini 为正本）
  ② 旧名回退命中（存量项目 .rfc-approved / .planner-done 不断链）
  ③ 两者皆无 → 报 missing（read_active_w 返回 "" / autodetect fail-soft 回退 dev/ 根）
加测精确语义：presence 优先（新名在位即以新名为准·不串读旧名内容）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
路径定位：本 test 在 tests/W27-S5/x.py → parents[2] = skill root（code-root）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = REPO_ROOT.parents[1]  # skills/qiyi-aicoder-env → 上两级 = plugin 根（含 agents/）
CHECKS_DIR = REPO_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as ec  # noqa: E402

SHIP_GATE = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _load_ship_gate():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本·非全局旧副本）。"""
    mod_name = "qiyi_ship_gate_w27s5"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


GATE = _load_ship_gate()


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


# ═════════════════════════════════════════════════════════════════
# AC-S5-5 — rfc-approved.ini 改名双认（DP6 heal 侧 read_active_w + DP7 gate 侧 autodetect）
# ═════════════════════════════════════════════════════════════════

def test_rfc_approved_renamed_dual_accept(tmp_path):
    """AC-S5-5 主测：新名 rfc-approved.ini 生效——heal 侧 read_active_w 读出 STORY +
    gate 侧 autodetect_artifact_root 推出 dev/{W}（独立断言两侧·禁 or）。"""
    (tmp_path / "rfc-approved.ini").write_text(
        "RFC_URL=https://x\nSCENE=S2\nSTORY=W41\n", encoding="utf-8")
    # heal 侧（qiyi_env_check.read_active_w）认新名
    assert ec.read_active_w(tmp_path) == "W41"
    # gate 侧（qiyi-ship-gate.autodetect_artifact_root）认新名 → dev/W41
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W41"


def test_read_active_w_old_name_fallback(tmp_path):
    """旧名回退：仅 .rfc-approved 在位（存量项目）→ heal 侧仍读出 STORY（不断链）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W42\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W42"


def test_read_active_w_both_missing_reports_missing(tmp_path):
    """两者皆无：read_active_w 返回 ""（missing·调用方据此软跳过）。"""
    assert ec.read_active_w(tmp_path) == ""


def test_read_active_w_new_name_takes_precedence(tmp_path):
    """双名同在：先认新名（rfc-approved.ini 的 STORY 生效·旧名不串读）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W43\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W43"


def test_read_active_w_presence_first_no_content_cascade(tmp_path):
    """presence 优先语义：新名在位但缺 STORY → 以新名为准返回 ""·不串读旧名内容。"""
    (tmp_path / "rfc-approved.ini").write_text("SCENE=S2\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == ""


def test_autodetect_artifact_root_old_name_fallback(tmp_path):
    """gate 侧旧名回退：仅 .rfc-approved 在位 → 仍推 dev/{W}（存量项目不破坏）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W44\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W44"


def test_autodetect_artifact_root_both_missing_falls_back_dev_root(tmp_path):
    """gate 侧两者皆无：fail-soft 回退 dev/ 根（missing·与原默认对齐·不抛）。"""
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev"


def test_autodetect_artifact_root_new_name_takes_precedence(tmp_path):
    """gate 侧双名同在：先认新名（rfc-approved.ini 的 STORY 推 dev/{W}）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W45\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W45"


def test_autodetect_presence_first_no_content_cascade(tmp_path):
    """gate 侧 presence 优先：新名在位但缺 STORY → 回退 dev/ 根·不串读旧名内容。"""
    (tmp_path / "rfc-approved.ini").write_text("SCENE=S2\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev"


def test_converge_never_protects_both_rfc_approved_names():
    """收编兜底双认：CONVERGE_DEV_NEVER 同时护新名 rfc-approved.ini + 旧名 .rfc-approved
    （位置绑定项目根·收编绝不搬·独立断言两名各自在）。"""
    never = set(ec.CONVERGE_DEV_NEVER)
    assert "rfc-approved.ini" in never
    assert ".rfc-approved" in never


def test_rfc_approved_consumers_use_new_name(tmp_path):
    """消费方一次全改：qiyi_env_check / ship-gate / claude-md-block / qiyi-generator /
    feishu-sync / SKILL.md 全部消费新名 rfc-approved.ini（逐项独立断言）。
    triage 改写（check_c 拦 .py 源码子串断言）：两个 .py 消费方改行为断言——
    仅新名在位时 heal 侧/gate 侧都真认它（消费新名的行为本体·比源码子串强）；
    .md 文档类消费方保留文本断言（check_c 文档放行·文本即其消费形态）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W77\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W77"  # qiyi_env_check 消费新名（行为）
    (tmp_path / "dev" / "W77").mkdir(parents=True)
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W77"  # ship-gate 消费新名（行为）
    block = _read("templates/claude-md-block.md")
    assert "rfc-approved.ini" in block
    gen = _read("templates/agents/qiyi-generator.md")
    assert "rfc-approved.ini" in gen
    feishu = _read("templates/pack/feishu-sync.md")
    assert "rfc-approved.ini" in feishu
    skill = _read("SKILL.md")
    assert "rfc-approved.ini" in skill


def test_rfc_approved_old_name_only_in_dual_accept_context():
    """旧点名活引用清零（双认载体除外）：claude-md-block / qiyi-generator / feishu-sync 中
    出现 .rfc-approved 的行必须是双认说明行（含「兼容」字样·写侧规则一律新名）。"""
    for rel in ("templates/claude-md-block.md",
                "templates/agents/qiyi-generator.md",
                "templates/pack/feishu-sync.md"):
        text = _read(rel)
        for ln in text.splitlines():
            if ".rfc-approved" in ln:
                assert "兼容" in ln, f"{rel} 旧名行须为双认说明行：{ln.strip()}"


# ═════════════════════════════════════════════════════════════════
# AC-S5-1 — planner-done.ini 改名双认（DP1 写入方主载体 + DP2 代码消费方）
# ═════════════════════════════════════════════════════════════════

def test_planner_done_renamed_dual_accept():
    """AC-S5-1 主测：planner-done.ini 为正本新名（写入方 qiyi-orchestrator.md 提示词）+
    旧名 .planner-done 兼容双认（CONVERGE_DEV_NEVER 收编兜底两名都护）+
    旧点名活引用仅剩双认说明行（独立断言·禁 or）。"""
    orch = _read("templates/agents/qiyi-orchestrator.md")
    assert "planner-done.ini" in orch
    # 旧点名只允许出现在双认说明行（含「兼容」字样·新落地一律写新名）
    for ln in orch.splitlines():
        if ".planner-done" in ln:
            assert "兼容" in ln, f"orchestrator 旧名行须为双认说明行：{ln.strip()}"
    never = set(ec.CONVERGE_DEV_NEVER)
    assert "planner-done.ini" in never   # 新名兜底护（收编绝不搬）
    assert ".planner-done" in never      # 旧名兼容仍护（双认不断链）


def test_planner_done_consumers_synced():
    """AC-S5-1：8 个消费方同步无旧名单认遗漏（orchestrator / qiyi_env_check /
    qiyi-planner-check / selftest / qiyi-planner-reviewer / SKILL.md / .gitignore /
    相关 tests·逐项独立断言）。"""
    # 1 qiyi-orchestrator.md（写入方主载体·新名 + 双认说明已在主测断言）
    orch = _read("templates/agents/qiyi-orchestrator.md")
    assert "planner-done.ini" in orch
    # 2 qiyi-planner-reviewer.md（triage 交接描述消费新名·零旧名残留）
    rv = _read("templates/agents/qiyi-planner-reviewer.md")
    assert "planner-done.ini" in rv
    assert ".planner-done" not in rv
    # 3 qiyi-planner-check.py（BLOCK 提示语消费新名·零旧名残留）
    pc = _read("templates/ship-gate/qiyi-planner-check.py")
    assert "planner-done.ini" in pc
    assert ".planner-done" not in pc
    # 4 selftest.py（接线顺序校验消费新名·零旧名残留）
    st = _read("selftest.py")
    assert "planner-done.ini" in st
    assert ".planner-done" not in st
    # 5 SKILL.md（双层评估关描述消费新名·旧名仅限双认说明行）
    skill = _read("SKILL.md")
    assert "planner-done.ini" in skill
    for ln in skill.splitlines():
        if ".planner-done" in ln:
            assert "兼容" in ln, f"SKILL.md 旧名行须为双认说明行：{ln.strip()}"
    # 6 .gitignore（兼容期新旧两名都忽略·独立断言）
    gi = _read(".gitignore")
    assert "planner-done.ini" in gi
    assert ".planner-done" in gi
    # 7 qiyi_env_check.py（CONVERGE_DEV_NEVER 双认·triage 改写：成员断言替代源码子串·
    #   行为本体 = 收编兜底名单真含两名·比源文本子串强）
    never = set(ec.CONVERGE_DEV_NEVER)
    assert "planner-done.ini" in never
    assert ".planner-done" in never
    # 8 相关 tests（W24-S4 orchestrator 接线断言消费新名）
    w24 = _read("tests/W24-S4/test_planner_reviewer_agent.py")
    assert "planner-done.ini" in w24


# ═════════════════════════════════════════════════════════════════
# 本 Story 触达 agent 三副本字节一致（templates/agents/ 源 + plugin 根 + 项目级）
# （orchestrator / planner-reviewer 三副本测试已在 tests/W24-S4/·此处补 generator）
# ═════════════════════════════════════════════════════════════════

def test_generator_triple_copy_byte_identical():
    """qiyi-generator.md（rfc-approved.ini 前置 gate 改名触达）三副本字节一致。"""
    src = (REPO_ROOT / "templates" / "agents" / "qiyi-generator.md").read_bytes()
    assert (PLUGIN_ROOT / "agents" / "qiyi-generator.md").read_bytes() == src, \
        "plugin 根 qiyi-generator.md 副本与源不一致"
    assert (PLUGIN_ROOT / ".claude" / "agents" / "qiyi-generator.md").read_bytes() == src, \
        "项目级 qiyi-generator.md 副本与源不一致"
