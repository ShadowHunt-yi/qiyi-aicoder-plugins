"""W25-S7 — 复盘模板 + flag 去点 rename + 全仓常量同步 + dispatch（D15/D16/D17）。

绑 contract design_points W25-S7-DP1..DP5 + acceptance AC-S7-1。
逐项独立断言（⛔ assert X or Y 二选一禁用·W15 D1-F）：
- DP1 retro.tmpl.md 存在含 5 节（结果/做对的/踩坑根因/教训 action items/顺延 backlog）
- DP2 dispatch prompt 模板化 + 批量门禁（归 orch-scaffold.sh 同批）
- DP3 gate 含 flag 去点新名 dev-done.yaml（交付态新名）
- DP4 gate 兼容期双认旧名 .dev-done.yaml（历史 dev/ 工件不断链）
- DP5 全仓散落常量同步（qiyi_env_check.py CONVERGE_DEV_NEVER 含去点新名 + agent 提示词去点）
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent

RETRO = SKILL_ROOT / "templates" / "pack" / "retro.tmpl.md"
SCAFFOLD = SKILL_ROOT / "scripts" / "orch-scaffold.sh"
GATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
ENV_CHECK = SKILL_ROOT / "checks" / "qiyi_env_check.py"
GEN_AGENT = SKILL_ROOT / "templates" / "agents" / "qiyi-generator.md"

NEW_FLAGS = ("dev-done.yaml", "unit-pass.yaml", "mock-integration-pass.yaml")
OLD_FLAGS = (".dev-done.yaml", ".unit-pass.yaml", ".mock-integration-pass.yaml")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ── DP1 retro.tmpl.md 存在含 5 节 ───────────────────────────────────────────
def test_retro_template_file_exists():
    assert RETRO.is_file()


def test_retro_template_has_retro_anchor():
    assert "retro" in _read(RETRO)


def test_retro_section_result():
    assert "结果" in _read(RETRO)


def test_retro_section_did_right():
    assert "做对的" in _read(RETRO)


def test_retro_section_pitfall_rootcause():
    text = _read(RETRO)
    assert "踩" in text
    assert "根因" in text


def test_retro_section_lessons_action_items():
    text = _read(RETRO)
    assert "教训" in text
    assert "action items" in text


def test_retro_section_backlog():
    assert "backlog" in _read(RETRO)


def test_retro_has_five_numbered_sections():
    # round2 #5 治脆断言：验 5 个全文标题行（对齐 retro.tmpl.md 真章节·非 '1.'/'5.' 子串）
    text = _read(RETRO)
    expected_headings = (
        "## 1. 结果",
        "## 2. 做对的",
        "## 3. 踩的坑 + 根因",
        "## 4. 教训 action items",
        "## 5. 顺延 backlog",
    )
    lines = text.splitlines()
    for h in expected_headings:
        # 标题须为整行（startswith·容忍行尾附注），不靠脆子串
        assert any(line.startswith(h) for line in lines), f"缺标题行: {h!r}"


# ── DP2 dispatch 模板化 + 批量门禁（归 orch-scaffold.sh）──────────────────────
def test_scaffold_has_dispatch_template():
    text = _read(SCAFFOLD)
    assert "dispatch" in text


def test_scaffold_has_batch_gate():
    text = _read(SCAFFOLD)
    # 批量门禁循环（D16）
    assert "gate-all" in text


# ── DP3 gate 含 flag 去点新名 dev-done.yaml ──────────────────────────────────
def test_gate_has_new_flag_names():
    text = _read(GATE)
    for f in NEW_FLAGS:
        assert f in text


# ── DP4 → W26-S2 P6 死常量清理：gate 侧点前缀旧名常量已删（真双认在 ENV_CHECK.CONVERGE_DEV_NEVER）──
def test_gate_recognizes_legacy_dotted_flag_names():
    """W26-S2 P6 适配：gate 侧点前缀旧名死常量已删（gate 内无消费方·check_b 按目录件数判定）。

    ⚠️ W26-S2 P6（RFC §1.4·根因 E）：原 W25-S7 验「gate 含点前缀旧名 .dev-done.yaml」（双认声明）·
    但 gate 内该旧名 tuple **无消费方**（check_b 不读 flag 名）= 纯死代码 → P6 删之。真双认的消费方
    在 qiyi_env_check.CONVERGE_DEV_NEVER（去点新名 + 点前缀旧名都在·见下方 test_env_check_*）。
    本测试改验：gate 侧已删点前缀旧名死常量（P6）·真双认在 ENV_CHECK。
    """
    text = _read(GATE)
    for f in OLD_FLAGS:
        assert f not in text, \
            f"W26-S2 P6：gate 侧点前缀旧名死常量 {f} 应已删（真双认在 ENV_CHECK.CONVERGE_DEV_NEVER）"
    # 真双认仍在 ENV_CHECK（点前缀旧名 + 去点新名都在·不断历史链）
    env_text = _read(ENV_CHECK)
    for f in OLD_FLAGS:
        assert f in env_text, \
            f"真双认消费方 ENV_CHECK.CONVERGE_DEV_NEVER 仍须含点前缀旧名 {f}（不断历史链）"


def test_gate_flag_dual_recognition_constant():
    """W26-S2 P6 适配：gate 侧只剩去点新名（点前缀旧名死常量删·真双认在 ENV_CHECK）。"""
    text = _read(GATE)
    # gate 侧保留去点新名命名声明（GENERATOR_FLAG_NAMES_NEW·orch-scaffold/agent grep 同源锚）
    assert "dev-done.yaml" in text
    # gate 侧点前缀旧名死常量已删（P6·真双认在 qiyi_env_check.CONVERGE_DEV_NEVER）
    assert ".dev-done.yaml" not in text, \
        "W26-S2 P6：gate 侧点前缀旧名 .dev-done.yaml 死常量应已删（真双认在 ENV_CHECK）"


# ── DP5 全仓散落常量同步（吃 D11 grep 全仓纪律）────────────────────────────
def test_env_check_converge_never_has_new_flag_names():
    # qiyi_env_check.py CONVERGE_DEV_NEVER 收编兜底白名单含去点新名（保护不被收编误移）
    text = _read(ENV_CHECK)
    for f in NEW_FLAGS:
        assert f in text


def test_env_check_keeps_legacy_dotted_flag_names():
    # 旧名（.dev-done.yaml）仍在白名单·双认不断历史链
    text = _read(ENV_CHECK)
    for f in OLD_FLAGS:
        assert f in text


def test_generator_agent_uses_dedotted_new_flag_names():
    # agent 提示词 flag 名去点（吃 D11 全仓同步·新落地一律用新名）
    text = _read(GEN_AGENT)
    for f in NEW_FLAGS:
        assert f in text


# ── round2 #2 flag 双认真消费方断言（import CONVERGE_DEV_NEVER·非源码子串浅断言）──
# triage 核实：gate check_b 按 evidence 目录件数判定·不读 flag 文件名 → gate 的
# GENERATOR_FLAG_NAMES 无消费点（命名声明而已）；flag 双认真消费方 = qiyi_env_check 的
# CONVERGE_DEV_NEVER（收编兜底白名单·防 flag 被 dev/ 收编移走）。改 import 真消费方做行为断言。
CHECKS_DIR = SKILL_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import CONVERGE_DEV_NEVER  # noqa: E402


def test_converge_never_protects_new_flag_names():
    # 真消费方：去点新名 flag 在 CONVERGE_DEV_NEVER（收编绝不移走·真行为断言）
    for f in NEW_FLAGS:
        assert f in CONVERGE_DEV_NEVER, f"{f} 不在 CONVERGE_DEV_NEVER（真消费方）·会被收编误移"


def test_converge_never_protects_legacy_dotted_flag_names():
    # 真消费方：点前缀旧名 flag 仍在 CONVERGE_DEV_NEVER（兼容期双认·历史链不断）
    for f in OLD_FLAGS:
        assert f in CONVERGE_DEV_NEVER, f"{f}（旧名）不在 CONVERGE_DEV_NEVER·历史工件断链"
