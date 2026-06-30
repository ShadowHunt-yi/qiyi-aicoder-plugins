"""W27-S5 — 语义层评审目录去点 planner-review/ + 机制层 planner-check 结果落盘。

机械绑 contract.yaml design_points::W27-S5-DP3（.planner-review/→planner-review/ 去点）
+ DP4（qiyi-planner-check.py 落盘 planner-review/planner-check-{date}.txt·原仅 stdout+退出码）
+ uat/W27-S5.md AC-S5-2/AC-S5-3。

落盘语义（DP4 最小实现）：stdout/stderr 行为照旧（PASS→stdout / BLOCK 明细→stderr）·
同步把同源原文写 {artifact_root}/planner-review/planner-check-{date}.txt（与语义层评审
报告同目录·原始输出可追溯·Mac/Obsidian 可见无点前缀）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
路径定位：本 test 在 tests/W27-S5/x.py → parents[2] = skill root（code-root）。
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLANNER_CHECK = REPO_ROOT / "templates" / "ship-gate" / "qiyi-planner-check.py"


def _load_planner_check_module():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本·非 home 副本）。"""
    mod_name = "qiyi_planner_check_w27s5"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, PLANNER_CHECK)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


CHK = _load_planner_check_module()


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


# ─────────────────────────────────────────────────────────────────
# 通过态基线 fixture（与 tests/W24-S4/test_planner_check.py 同源·6 校验全过）。
# ─────────────────────────────────────────────────────────────────

_GOOD_STORIES = """\
rfc: TESTRFC
stories:
  - id: T-S1
    goal: 第一个 Story
    dep: []
  - id: T-S2
    goal: 第二个 Story
    dep: [T-S1]
"""

_GOOD_CONTRACT = """\
rfc: TESTRFC
scene: S2
code_root: skills/x/

design_points:
  - id: T-S1-DP1
    story: T-S1
    grep: def check_planner_output
    file: templates/ship-gate/qiyi-planner-check.py
  - id: T-S2-DP1
    story: T-S2
    grep: "name: qiyi-planner-reviewer"
    file: templates/agents/qiyi-planner-reviewer.md

acceptance:
  - ac: AC-1
    test_id: test_planner_check_six_static
  - ac: AC-2
    test_id: test_planner_reviewer_agent_frontmatter
"""


def _write_artifact(tmp_path: Path, contract: str = _GOOD_CONTRACT,
                    stories: str = _GOOD_STORIES) -> Path:
    (tmp_path / "contract.yaml").write_text(contract, encoding="utf-8")
    (tmp_path / "stories.yaml").write_text(stories, encoding="utf-8")
    return tmp_path


def _persisted_files(root: Path) -> list:
    """落盘文件清单（按文件名前缀 planner-check- 收·避免跨日竞态钉死日期字面）。"""
    out_dir = root / "planner-review"
    if not out_dir.is_dir():
        return []
    return sorted(out_dir.glob("planner-check-*.txt"))


# ═════════════════════════════════════════════════════════════════
# AC-S5-3 — planner-check 机制层结果落盘（PASS 路 + BLOCK 路 + 命名规范）
# ═════════════════════════════════════════════════════════════════

def test_planner_check_persists_output(tmp_path, capsys):
    """AC-S5-3 主测：真跑 main() 后 planner-review/planner-check-{date}.txt 存在 +
    内容含校验结果原文（与 stdout 同源可追溯·独立断言文件存在 + 内容真·禁 or）。"""
    root = _write_artifact(tmp_path)
    rc = CHK.main(["qiyi-planner-check.py", str(root)])
    assert rc == 0
    files = _persisted_files(root)
    assert len(files) == 1, f"应恰落 1 个 planner-check-*.txt·实际 {files}"
    out_file = files[0]
    # 文件名形如 planner-check-YYYY-MM-DD.txt（{date} 即 ISO 日期）
    assert re.fullmatch(r"planner-check-\d{4}-\d{2}-\d{2}\.txt", out_file.name), \
        f"落盘文件名须为 planner-check-{{date}}.txt·实际 {out_file.name}"
    content = out_file.read_text(encoding="utf-8")
    # triage 改写（check_c 拦子串断言）：同源断言严格强于子串——console 打出的 PASS 全文
    #   （含「[qiyi-planner-check] PASS」行）原文必须出现在落盘内容里·可追溯性本质验证。
    captured = capsys.readouterr()
    assert captured.out.strip() != ""
    assert captured.out.strip() in content


def test_planner_check_persists_block_output(tmp_path, capsys):
    """AC-S5-3：BLOCK 路同样落盘——fail 明细原文可追溯（独立断言退出码 + 文件 + 明细）。"""
    bad_contract = _GOOD_CONTRACT.replace(
        "    grep: def check_planner_output\n",
        "    grep: def check_planner_output\n    token: x\n")
    root = _write_artifact(tmp_path, contract=bad_contract)
    rc = CHK.main(["qiyi-planner-check.py", str(root)])
    assert rc == 1
    files = _persisted_files(root)
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    # triage 改写（check_c 拦子串断言）：同源断言加强为逐行全覆盖——console stderr 的
    #   每一行（含 BLOCK 总结行 + 「词表外字段 token」fail 明细行）原文都在落盘内容里·
    #   比单 token 子串断言严格更强（明细原文可追溯）。
    captured = capsys.readouterr()
    err_lines = captured.err.strip().splitlines()
    assert len(err_lines) >= 1
    for ln in err_lines:
        assert ln in content, f"stderr 行未落盘：{ln}"


def test_planner_check_persist_dir_no_dot_prefix(tmp_path):
    """AC-S5-3 配套：落盘目录 = planner-review（去点·Mac/Obsidian 可见）·
    不产生点前缀目录 .planner-review（独立断言新目录在 + 旧点目录不在）。"""
    root = _write_artifact(tmp_path)
    CHK.main(["qiyi-planner-check.py", str(root)])
    assert (root / "planner-review").is_dir()
    assert not (root / ".planner-review").exists()


def test_planner_check_persist_failsoft_on_unwritable_dir(tmp_path, capsys):
    """落盘 fail-soft：planner-review 位置被同名普通文件占位（mkdir 必败）→
    校验结论与退出码不受影响（落盘是增益不是新故障面·独立断言 rc + stdout 照旧）。"""
    root = _write_artifact(tmp_path)
    (root / "planner-review").write_text("占位文件·非目录", encoding="utf-8")
    rc = CHK.main(["qiyi-planner-check.py", str(root)])
    assert rc == 0   # 校验本身 PASS·不因落盘失败改判
    captured = capsys.readouterr()
    assert "PASS" in captured.out


# ═════════════════════════════════════════════════════════════════
# AC-S5-2 — 语义层评审目录去点 planner-review/（消费方同步 + 旧点名无活引用）
# ═════════════════════════════════════════════════════════════════

def test_planner_review_dir_no_dot():
    """AC-S5-2 主测：orchestrator + planner-reviewer 提示词评审报告目录用去点
    planner-review/·旧点名 .planner-review 无活引用（逐项独立断言·禁 or）。"""
    orch = _read("templates/agents/qiyi-orchestrator.md")
    assert "planner-review/" in orch
    assert ".planner-review" not in orch
    rv = _read("templates/agents/qiyi-planner-reviewer.md")
    assert "planner-review/" in rv
    assert ".planner-review" not in rv


def test_planner_review_no_dot_refs_in_code_consumers():
    """AC-S5-2：代码消费方零旧点名引用（qiyi_env_check / qiyi-ship-gate / qiyi-planner-check
    均不得引用 .planner-review·逐文件独立断言）。"""
    for rel in ("checks/qiyi_env_check.py",
                "templates/ship-gate/qiyi-ship-gate.py",
                "templates/ship-gate/qiyi-planner-check.py"):
        src = _read(rel)
        assert ".planner-review" not in src, f"{rel} 残留旧点名 .planner-review 活引用"


def test_planner_review_new_name_in_planner_check_persist_path():
    """AC-S5-2/DP4 交叉：qiyi-planner-check.py 落盘路径消费去点新名 planner-review
    （与语义层同目录·源文本独立断言）。"""
    pc = _read("templates/ship-gate/qiyi-planner-check.py")
    assert "planner-review" in pc
    assert "planner-check-" in pc   # DP4 锚：落盘文件名前缀字面量
