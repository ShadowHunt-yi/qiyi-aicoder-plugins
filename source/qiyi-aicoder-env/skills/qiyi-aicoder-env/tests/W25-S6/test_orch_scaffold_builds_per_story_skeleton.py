"""W25-S6 — orchestrator 脚手架脚本 + verdict 覆写工具（D12/D14）。

绑 contract design_points W25-S6-DP1..DP3 + acceptance AC-S6-1。
逐项独立断言（⛔ assert X or Y 二选一禁用·W15 D1-F）：
- DP1 orch-scaffold.sh 存在·建 per-story 骨架（subagent-share/{story}/{generator,evaluator,reviewer}/evidence）
- DP2 脚手架边界红线注释·不做流程决策（triage / needs_ceo / 范围拍板仍归主 agent）
- DP3 overwrite-verdict.py 存在·覆写 reviewer json verdict 不漏字段 / 不破 json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SCAFFOLD = SKILL_ROOT / "scripts" / "orch-scaffold.sh"
OVERWRITE = SKILL_ROOT / "scripts" / "overwrite-verdict.py"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ── DP1 orch-scaffold.sh 存在 + 建 per-story 骨架 ────────────────────────────
def test_orch_scaffold_file_exists():
    assert SCAFFOLD.is_file()


def test_orch_scaffold_has_orch_scaffold_anchor():
    # contract grep 锚 orch-scaffold（DP1）
    assert "orch-scaffold" in _read(SCAFFOLD)


def test_orch_scaffold_builds_three_agent_dirs():
    text = _read(SCAFFOLD)
    # per-story 骨架三 agent 子目录
    assert "generator" in text
    assert "evaluator" in text
    assert "reviewer" in text


def test_orch_scaffold_builds_evidence_dir():
    text = _read(SCAFFOLD)
    assert "evidence" in text


def test_orch_scaffold_subagent_share_path():
    text = _read(SCAFFOLD)
    assert "subagent-share" in text


def test_orch_scaffold_really_builds_skeleton(tmp_path):
    # 真跑：建出 per-story 骨架目录树
    # W27-S2 DP2 适配：脚手架新增项目根守卫（cwd 须含 dev/ 或 .claude-plugin/ 或
    # DEV-REPO-MARKER.md 任一）·tmp cwd 建 dev/ 过守卫（模拟真实项目根形态）
    (tmp_path / "dev").mkdir(exist_ok=True)
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "W99", "W99-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    base = tmp_path / "dev" / "W99" / "subagent-share" / "W99-S1"
    assert (base / "generator" / "evidence").is_dir()
    assert (base / "evaluator" / "evidence").is_dir()
    assert (base / "reviewer" / "evidence").is_dir()


# ── round2 #1 run_gate artifact-root per-W 对齐（high·三路铁证）──────────────
# build_skeleton 建在 dev/$W/subagent-share/$story·gate 按 {artifact_root}/contract.yaml
# + {artifact_root}/subagent-share/{story}/ 读·run_gate 硬编码 --artifact-root dev 会去
# dev/ 顶层找空 → per-W 布局下 file_missing 假 fail。run_gate 必须传 dev/$W。
def test_run_gate_passes_per_w_artifact_root():
    text = _read(SCAFFOLD)
    # run_gate 传的 artifact-root 必含 per-W（dev/$W）·不得是裸 dev 顶层
    assert '--artifact-root "dev/$W"' in text


def test_run_gate_does_not_use_bare_dev_artifact_root():
    text = _read(SCAFFOLD)
    # ⛔ 不得残留硬编码裸 `--artifact-root dev`（无 /$W 后缀）
    import re as _re
    # 匹配 --artifact-root dev 后紧跟行尾或空白（非 dev/$W）
    bare = _re.search(r"--artifact-root dev(?![/\w])", text)
    assert bare is None, "run_gate 残留裸 --artifact-root dev（per-W 布局下 file_missing 假 fail）"


def test_run_gate_really_passes_per_w_root(tmp_path):
    # 真跑：建 per-W 骨架 + contract → 跑 --gate → 验 gate 不报 file_missing（artifact-root 对）
    # W27-S2 DP2 适配：tmp cwd 建 dev/ 过项目根守卫
    (tmp_path / "dev").mkdir(exist_ok=True)
    # 先建骨架
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "W99", "W99-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    # 造最小 contract（per-W 落点 dev/W99/contract.yaml）+ 3 件 evidence + reviewer json
    dev_w = tmp_path / "dev" / "W99"
    (dev_w / "contract.yaml").write_text(
        "code_root: ./\n"
        "design_points:\n"
        "  - id: W99-S1-DP1\n"
        "    grep: ZZMARKER\n"
        "    file: marker.txt\n"
        "    story: W99-S1\n",
        encoding="utf-8",
    )
    (tmp_path / "marker.txt").write_text("ZZMARKER\n", encoding="utf-8")
    gen_ev = dev_w / "subagent-share" / "W99-S1" / "generator" / "evidence"
    for i in range(3):
        (gen_ev / f"e{i}.txt").write_text(f"evidence {i}\n", encoding="utf-8")
    rev = dev_w / "subagent-share" / "W99-S1" / "reviewer"
    for route in ("codereview", "adversarial", "edgecase"):
        (rev / f"{route}.json").write_text(
            json.dumps({"route": route, "verdict": "approved"}), encoding="utf-8")
    # 跑 gate（验 artifact-root 解析对·能读到 per-W contract）
    proc2 = subprocess.run(
        ["bash", str(SCAFFOLD), "W99", "--gate", "W99-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    out = proc2.stdout
    # artifact-root 错（裸 dev）→ gate 早退「artifact-root not found: dev」无 JSON·或读不到 contract
    assert "artifact-root not found" not in out + proc2.stderr, (
        f"gate artifact-root 解析失败（没对齐 per-W dev/$W）: {out} {proc2.stderr}")
    # 解析 JSON·check_a 命中 ZZMARKER（artifact-root=dev/W99 解析正确·读到 contract）
    data = json.loads(out)
    a = data["checks"]["a"]
    assert a["samples"].get("reason") != "contract_yaml_missing", (
        f"gate 找不到 per-W contract（artifact-root 没对齐）: {out}")
    assert a["samples"]["hit_rate"] == 1.0, f"check_a 未命中（artifact-root 错）: {out}"


# ── round2 #3 参数清洗（low·防 ../ 路径越界 mkdir）─────────────────────────
def test_scaffold_rejects_w_path_traversal(tmp_path):
    # W 含 ../ → 拒绝（非法格式）·不得 mkdir 越界
    # W27-S2 DP2 适配：建 dev/ 过守卫·让本测试继续测「参数清洗拒绝」而非被守卫先拒
    (tmp_path / "dev").mkdir(exist_ok=True)
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "../evil", "../evil-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode != 0, "含 ../ 的 W 应被拒绝"
    # 不得在 tmp_path 外建出越界目录
    assert not (tmp_path.parent / "evil").exists()


def test_scaffold_rejects_story_path_traversal(tmp_path):
    # story 含 ../ → 拒绝
    # W27-S2 DP2 适配：建 dev/ 过守卫·让本测试继续测「参数清洗拒绝」而非被守卫先拒
    (tmp_path / "dev").mkdir(exist_ok=True)
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "W99", "../../etc/W99-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode != 0, "含 ../ 的 story 应被拒绝"


def test_scaffold_rejects_malformed_w(tmp_path):
    # W 非 W\d+ 格式 → 拒绝
    # W27-S2 DP2 适配：建 dev/ 过守卫·让本测试继续测「参数清洗拒绝」而非被守卫先拒
    (tmp_path / "dev").mkdir(exist_ok=True)
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "foo", "foo-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode != 0, "非 W\\d+ 格式的 W 应被拒绝"


def test_scaffold_accepts_legal_params(tmp_path):
    # 合法 W + story 仍正常建骨架（清洗不误杀合法值）
    # W27-S2 DP2 适配：tmp cwd 建 dev/ 过项目根守卫
    (tmp_path / "dev").mkdir(exist_ok=True)
    proc = subprocess.run(
        ["bash", str(SCAFFOLD), "W99", "W99-S1"],
        cwd=str(tmp_path), capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert (tmp_path / "dev" / "W99" / "subagent-share" / "W99-S1" / "generator" / "evidence").is_dir()


# ── DP2 边界红线注释·不做流程决策 ───────────────────────────────────────────
def test_orch_scaffold_boundary_redline_triage():
    text = _read(SCAFFOLD)
    # contract grep 锚 "triage / needs_ceo / 范围拍板"（DP2）
    assert "triage" in text


def test_orch_scaffold_boundary_redline_needs_ceo():
    text = _read(SCAFFOLD)
    assert "needs_ceo" in text


def test_orch_scaffold_boundary_redline_scope_decision():
    text = _read(SCAFFOLD)
    assert "范围拍板" in text


# ── DP3 overwrite-verdict.py 覆写 verdict 不漏字段 / 不破 json ────────────────
def test_overwrite_verdict_file_exists():
    assert OVERWRITE.is_file()


def test_overwrite_verdict_has_anchor():
    assert "overwrite-verdict" in _read(OVERWRITE)


def test_overwrite_verdict_preserves_fields_and_valid_json(tmp_path):
    # 造一份 reviewer json·覆写 verdict·验：verdict 改了 + 其余字段不漏 + 仍是合法 json
    src = {
        "route": "codereview",
        "verdict": "changes_requested",
        "findings": [{"severity": "high", "msg": "x"}],
        "reviewer": "qiyi-reviewer-codereview",
        "ts": "2026-06-09T00:00:00Z",
    }
    j = tmp_path / "reviewer.json"
    j.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(OVERWRITE), str(j),
         "--verdict", "approved", "--reason", "triage 读码核实属实"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr

    out = json.loads(j.read_text(encoding="utf-8"))  # 仍是合法 json（解析不抛）
    assert out["verdict"] == "approved"               # verdict 覆写为最终值
    assert out["route"] == "codereview"               # 其余字段不漏
    assert out["findings"] == src["findings"]
    assert out["reviewer"] == "qiyi-reviewer-codereview"
    assert out["ts"] == "2026-06-09T00:00:00Z"


# ── round2 #4 overwrite-verdict.py 原子写（low·防崩溃中途截断）──────────────
def test_overwrite_verdict_uses_atomic_replace():
    # 实现用 temp 文件 + os.replace 原子写（崩溃中途不留半截 json）
    text = _read(OVERWRITE)
    assert "os.replace" in text, "overwrite-verdict 应用 os.replace 原子写（防崩溃截断）"


def test_overwrite_verdict_atomic_write_still_correct(tmp_path):
    # 原子写后内容仍正确（行为不回退）
    src = {"route": "codereview", "verdict": "changes_requested", "x": [1, 2, 3]}
    j = tmp_path / "reviewer.json"
    j.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(OVERWRITE), str(j), "--verdict", "approved"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(j.read_text(encoding="utf-8"))
    assert out["verdict"] == "approved"
    assert out["x"] == [1, 2, 3]
    # 原子写不留临时残骸
    leftovers = [p.name for p in tmp_path.iterdir() if p.name != "reviewer.json"]
    assert leftovers == [], f"原子写残留临时文件: {leftovers}"


def test_overwrite_verdict_rejects_illegal_verdict(tmp_path):
    # 覆写值必在词表内（approved / changes_requested）·非法值拒绝（不破 json）
    src = {"route": "codereview", "verdict": "approved"}
    j = tmp_path / "reviewer.json"
    j.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    before = j.read_text(encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(OVERWRITE), str(j), "--verdict", "bogus"],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    # 拒绝时不破坏原 json
    assert j.read_text(encoding="utf-8") == before
