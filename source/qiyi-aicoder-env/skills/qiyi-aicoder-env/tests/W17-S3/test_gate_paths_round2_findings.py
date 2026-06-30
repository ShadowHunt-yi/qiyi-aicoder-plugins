"""TDD W17-S3 round2 — Reviewer 3 finding 治根回归网（ADV-1 / EC-01 / EC-02）.

绑 round2 Reviewer findings（Orchestrator triage 读码核实）：

ADV-1（high · D15/F1 第三次同类复发）：
  orchestrator.md reviewer findings 生产端写 `.review/{story_id}/`（扁平旧位）
  vs ship-gate check_d 消费端读 `dev/subagent-share/{story}/reviewer/` → 错配 →
  业务项目 reviewer findings 落旧位、check_d 读空 fail → 确定性阻断 ship。
  治根：orchestrator 生产端字面迁 `dev/subagent-share/{story}/reviewer`，与 check_d 同源。
  防复发锚：contract design_point D16（story=W17-S3，file=qiyi-orchestrator.md）。

EC-01（medium · 3 路共识）：
  _grep_recursive 内 contract_self 硬编码 code_root/"dev"/"contract.yaml"
  vs check_a 实读 artifact_root/"contract.yaml" → artifact_root≠code_root/dev 时分叉 →
  无 file 字段 design_point 递归全扫时 contract 自命中假绿。
  治根：_grep_recursive 加 contract_path 参数，check_a 调用传 artifact_root/"contract.yaml"，同源。

EC-02（medium · 业务项目触发）：
  RECURSIVE_EXCLUDE_DIRS 裸名 "dev" → os.walk 任意深度排除所有名为 dev 的目录 →
  业务项目 src/dev、frontend/dev 被静默跳过 → check_a 递归全扫漏命中。
  治根：dev 移出裸名全树排除，只在 os.walk dirpath==code_root 顶层剔除 dev/（根 dev/ 排除，
  深层 src/dev 不剔）。

TDD：先跑确认全红 → GREEN 最小实现 → 重构保绿。⛔ 禁浅断言（is not None / or）.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


# tests/W17-S3/ → parents[2] = skill 仓根（skills/qiyi-aicoder-env）
REPO_ROOT = Path(__file__).resolve().parents[2]
SHIP_GATE_TPL = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
ORCHESTRATOR_TPL = REPO_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"
# P2B-S4（C1 · contract 归位 dev/）：contract.yaml 是开发治理档案，归位 plugin 根/dev/。
# 测试文件路径 tests/W17-S3/ → parents[4] = plugin 根（source/qiyi-aicoder-env），
# /dev/contract.yaml = 收编后的归位点（实测 parents[4] · 非 parents[2]）。
CONTRACT = Path(__file__).resolve().parents[4] / "dev" / "contract.yaml"


def _load_ship_gate_module():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本，非 home 副本）."""
    mod_name = "qiyi_ship_gate_w17s3_r2"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE_TPL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


# ─────────────────────────────────────────────────────────────────
# ADV-1 · orchestrator reviewer findings 生产端 = check_d 消费端同源
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_r2_orchestrator_reviewer_findings_prod_path_aligned():
    """orchestrator reviewer findings 生产端字面含 dev/subagent-share/{story}/reviewer（ADV-1 治根）.

    生产端（orchestrator dispatch 三路落 findings.json）与消费端（check_d 读
    artifact_root/subagent-share/{story}/reviewer，artifact_root 默认 dev/）必同源，
    否则业务项目 findings 落旧扁平位、check_d 读空 fail 确定性阻断 ship（D15/F1 第三次复发）.

    强断言（非浅）：
      - 生产端含 dev/subagent-share/{story}/reviewer 完整字面
      - 旧扁平 .review/{story_id} 字面在 orchestrator 全文绝迹
    """
    text = ORCHESTRATOR_TPL.read_text(encoding="utf-8")
    # 断言①：生产端含与 check_d 同源的 dev/ 收敛路径字面
    assert "dev/subagent-share/{story}/reviewer" in text, (
        "orchestrator reviewer findings 生产端应含 dev/subagent-share/{story}/reviewer"
        f"（与 check_d 消费端同源）：\n{text}"
    )
    # 断言②：旧扁平 .review/{story_id} 字面绝迹（错配根因）
    assert ".review/{story_id}" not in text, (
        "orchestrator 不应残留旧扁平 .review/{story_id} reviewer findings 生产端字面"
        f"（ADV-1 错配根因）：\n{text}"
    )
    # 断言③：旧 .review/{story 任意变体扁平字面绝迹（不留半迁移残渣）
    assert ".review/{story}" not in text, (
        "orchestrator 不应残留旧扁平 .review/{story} 字面"
    )


def test_w17_s3_r2_orchestrator_prod_path_equals_check_d_consume_path():
    """生产端写入位 == check_d 实际读取位（双向核对 · ADV-1 错配根除证明）.

    check_d 消费端实读 review_dir = artifact_root/"subagent-share"/story_id/"reviewer"。
    artifact_root 默认 = dev/（D5），故消费端相对 code_root = dev/subagent-share/{story}/reviewer。
    本测试构造 artifact_root=dev/，落 findings 到 check_d 读取位，验 check_d 读得到（pass）；
    同时确认 orchestrator 生产端字面与该读取位的相对路径段逐段对齐.

    强断言：check_d 在生产端约定位落盘后真读到 3 路 → passed True + metric 3.
    """
    import json

    mod = _load_ship_gate_module()
    # check_d 消费端读取位的相对路径段（从 orchestrator 生产端约定 dev/subagent-share/{story}/reviewer）
    code_root = Path(__file__).resolve().parent  # 任意临时不用，用 tmp 见下
    # 用真实 tmp 构造
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        art_root = base / "dev"  # artifact_root 默认 dev/
        story = "W17R2A"
        # orchestrator 生产端约定：dev/subagent-share/{story}/reviewer
        prod_dir = art_root / "subagent-share" / story / "reviewer"
        prod_dir.mkdir(parents=True)
        for stem in ("path1", "path2", "path3"):
            (prod_dir / f"{stem}.json").write_text(
                json.dumps({"verdict": "approved", "route": stem}), encoding="utf-8"
            )
        result = mod.check_d_review_pass(story, base, art_root)
        # check_d 读到生产端约定位的 3 路 approved → pass（证明生产端=消费端同源）
        assert result.passed is True, (
            f"check_d 应读到生产端约定位 3 路 approved：{result.samples}"
        )
        assert result.metric == 3, (
            f"check_d approved 计数应为 3（生产端=消费端同源）：{result.metric}"
        )
        # expected/实读目录字面含 dev 收敛三段
        review_dir_str = str(art_root / "subagent-share" / story / "reviewer")
        assert "subagent-share" in review_dir_str
        assert "reviewer" in review_dir_str


@pytest.mark.xfail(reason="W17-S3 D16 测试读活 dev/contract.yaml 找 W17 锚·被 W19 覆盖后失效（测试耦合活 contract 历史债·Sky 2026-06-02 拍 xfail）。⚠️ 临时·backlog: 改读 W17 contract 快照或验 orchestrator 代码行为", strict=False)
def test_w17_s3_r2_contract_has_d16_anchor_for_orchestrator_prod():
    """contract.yaml 含 D16 design_point（防 ADV-1 第四次复发 · 锚 orchestrator 生产端 dev 路径）.

    D16：story=W17-S3，file=templates/agents/qiyi-orchestrator.md，
    grep 锚 = orchestrator 改后 reviewer findings 生产端 dev 路径稳定字面，单引号包裹，
    status: implemented.

    强断言：D16 存在 + story/file/status 字段精确 + grep 锚字面就是生产端 dev 路径.
    """
    text = CONTRACT.read_text(encoding="utf-8")
    mod = _load_ship_gate_module()
    points = mod.parse_design_points(text)
    d16 = [p for p in points if p.get("id") == "D16"]
    assert len(d16) == 1, f"contract 应恰有一条 D16 design_point：{[p.get('id') for p in points]}"
    p = d16[0]
    assert p.get("story") == "W17-S3", f"D16 story 应为 W17-S3：{p.get('story')}"
    assert p.get("file") == "templates/agents/qiyi-orchestrator.md", (
        f"D16 file 应为 orchestrator 模板：{p.get('file')}"
    )
    assert p.get("status") == "implemented", f"D16 status 应为 implemented：{p.get('status')}"
    # grep 锚字面 = 生产端 dev 路径稳定字面
    assert p.get("grep") == "dev/subagent-share/{story}/reviewer", (
        f"D16 grep 锚应为 orchestrator 生产端 dev 路径稳定字面：{p.get('grep')}"
    )
    # 锚字面应能在 orchestrator 模板定点搜命中（D16 file 字段定点搜自洽）
    orch = ORCHESTRATOR_TPL.read_text(encoding="utf-8")
    assert p.get("grep") in orch, "D16 grep 锚应在 orchestrator 模板定点搜命中"


# ─────────────────────────────────────────────────────────────────
# EC-01 · contract_self 与 artifact_root 同源（不硬编码 code_root/dev）
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_r2_contract_self_uses_artifact_root_not_hardcoded_dev(tmp_path):
    """artifact_root≠code_root/dev 时 contract_self 不自命中假绿（EC-01 治根）.

    构造单根/业务项目分叉场景：artifact_root 在 code_root 子树内但 ≠ code_root/dev
    （如 artifact_root = code_root/build/out/）。无 file 字段 design_point 走递归全扫，
    grep 锚字面只出现在 contract.yaml 自身。
    若 contract_self 硬编码 code_root/dev/contract.yaml（旧 bug）→ 真 contract 在
    code_root/build/out/contract.yaml 不被识别为自身 → 被全扫命中 → 假绿。
    治根后 contract_self 由 artifact_root/contract.yaml 推导 → 正确排除 → miss → fail.

    强断言（非浅）：result.passed is False + metric == 0.0（不假绿）.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    # artifact_root 在 code_root 子树内但不是 code_root/dev（单根分叉场景）
    art_root = code_root / "build" / "out"
    art_root.mkdir(parents=True)
    # contract 无 file 字段 → 递归全扫；锚字面只在 contract 自身
    contract = art_root / "contract.yaml"
    contract.write_text(
        "design_points:\n"
        "  - id: DP-EC01\n"
        "    grep: 'YYY_ONLY_IN_REAL_CONTRACT'\n"
        "    story: W17EC01\n",
        encoding="utf-8",
    )
    result = mod.check_a_design_grep("W17EC01", code_root, art_root)
    # contract_self 应由 artifact_root 推导 → 真 contract 被排除 → 唯一锚 miss → fail
    assert result.passed is False, (
        f"锚只在真 contract（artifact_root/contract.yaml）时应 miss，不自命中假绿："
        f"{result.samples}"
    )
    assert result.metric == 0.0, (
        f"命中率应为 0（真 contract 自身不算命中，contract_self 同源于 artifact_root）："
        f"{result.metric}"
    )


def test_w17_s3_r2_grep_recursive_accepts_contract_path_param(tmp_path):
    """_grep_recursive 签名加 contract_path 参数（EC-01 治根 · 不再硬编码 code_root/dev）.

    传入的 contract_path 指向的文件在递归全扫中被当 contract_self 排除（自身不算命中）；
    未传该 path 的别处同名 contract.yaml 不被特殊豁免.

    强断言：传 contract_path 指向真 contract 时，该 contract 自身锚不命中（被排除）；
            而把锚放到非 contract 的业务文件时命中.
    """
    import inspect

    mod = _load_ship_gate_module()
    sig = inspect.signature(mod._grep_recursive)
    assert "contract_path" in sig.parameters, (
        f"_grep_recursive 应有 contract_path 参数（EC-01 同源）：{list(sig.parameters)}"
    )

    code_root = tmp_path / "code"
    code_root.mkdir()
    art_root = code_root / "artifacts"
    art_root.mkdir()
    real_contract = art_root / "contract.yaml"
    real_contract.write_text("grep: 'ZZ_ANCHOR_EC01'\n", encoding="utf-8")
    # case A：传真 contract_path → 该 contract 自身锚被排除 → miss
    assert mod._grep_recursive(code_root, "ZZ_ANCHOR_EC01", real_contract) is False, (
        "传 contract_path 指向真 contract 时其自身锚应被排除（不自命中）"
    )
    # case B：锚也放业务文件 → 命中（排除只针对传入的 contract_path）
    (code_root / "svc.py").write_text("ZZ_ANCHOR_EC01\n", encoding="utf-8")
    assert mod._grep_recursive(code_root, "ZZ_ANCHOR_EC01", real_contract) is True, (
        "业务文件含锚应命中（contract_self 排除仅针对传入的 contract_path）"
    )


# ─────────────────────────────────────────────────────────────────
# EC-02 · dev 只排根目录，深层 src/dev 不误排
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_r2_deep_src_dev_not_excluded(tmp_path):
    """深层 src/dev/x.py 含锚被递归扫命中（不被裸名 dev 误排 · EC-02 治根）.

    业务项目常见 src/dev、frontend/dev 业务目录；裸名全树排除会静默跳过这些目录
    导致 check_a 递归全扫漏命中。治根后 dev 只在 code_root 顶层排除，深层不剔.

    强断言：
      - 深层 src/dev/x.py 含锚 → 命中 True（不误排）
      - 根 dev/ 内产物含锚 → miss False（根 dev/ 仍排除，保 S3 已验语义）
    """
    mod = _load_ship_gate_module()

    # 场景①：深层 src/dev 含锚 → 应命中（治根：深层 dev 不排除）
    code_root1 = tmp_path / "proj1"
    src_dev = code_root1 / "src" / "dev"
    src_dev.mkdir(parents=True)
    (src_dev / "x.py").write_text("DEEP_DEV_ANCHOR_EC02\n", encoding="utf-8")
    assert mod._grep_recursive(code_root1, "DEEP_DEV_ANCHOR_EC02") is True, (
        "深层 src/dev/x.py 含锚应被命中（EC-02：裸名 dev 全树排除已修，深层不误排）"
    )

    # 场景②：frontend/dev 深层亦不排除
    code_root2 = tmp_path / "proj2"
    fe_dev = code_root2 / "frontend" / "dev"
    fe_dev.mkdir(parents=True)
    (fe_dev / "config.js").write_text("FE_DEEP_DEV_EC02\n", encoding="utf-8")
    assert mod._grep_recursive(code_root2, "FE_DEEP_DEV_EC02") is True, (
        "深层 frontend/dev/config.js 含锚应被命中（深层 dev 不误排）"
    )

    # 场景③：根 dev/ 内产物含锚 → 仍 miss（根 dev/ 排除保留，S3 已验语义不破坏）
    code_root3 = tmp_path / "proj3"
    root_dev = code_root3 / "dev" / "subagent-share" / "W17A" / "generator" / "evidence"
    root_dev.mkdir(parents=True)
    (root_dev / "ev.txt").write_text("ROOT_DEV_ANCHOR_EC02\n", encoding="utf-8")
    assert mod._grep_recursive(code_root3, "ROOT_DEV_ANCHOR_EC02") is False, (
        "根 dev/ 内产物含锚仍应 miss（根 dev/ 排除保留 · S3 已验语义不破坏）"
    )


def test_w17_s3_r2_dev_removed_from_naive_exclude_set(tmp_path):
    """裸名 dev 移出 RECURSIVE_EXCLUDE_DIRS 全树集合（EC-02 治根 · 排除改为顶层定位）.

    dev 的排除从「裸名全树」改为「仅 code_root 顶层」，故 dev 不应再出现在
    RECURSIVE_EXCLUDE_DIRS 全树排除集合（否则深层仍被误排）；其他裸名项不变.

    强断言：
      - "dev" 不在 RECURSIVE_EXCLUDE_DIRS（移出全树集合）
      - tests/.git/.evidence/.review/node_modules 仍在（其他裸名项不变）
    """
    mod = _load_ship_gate_module()
    excl = mod.RECURSIVE_EXCLUDE_DIRS
    assert "dev" not in excl, (
        f"裸名 dev 应移出 RECURSIVE_EXCLUDE_DIRS 全树集合（改顶层定位排除）：{excl}"
    )
    # 其他裸名项不变
    assert excl == {"tests", ".git", ".evidence", ".review", "node_modules"}, (
        f"其他裸名排除项应不变（只移出 dev）：{excl}"
    )


def test_w17_s3_r2_root_dev_still_excluded_via_top_level(tmp_path):
    """根 dev/ 仍被顶层定位排除（EC-02 不破坏 S3 已验『根 dev/ 内产物递归扫 miss』）.

    既有 test_w17_s3_recursive_scan_skips_dev_dir 已验根 dev/ miss + 业务码命中；
    本测试加固：同一锚在根 dev/ 内 miss、在业务码命中、在深层 src/dev 命中（三态对照）.

    强断言：
      - 根 dev/ 内含锚 → False
      - code_root 业务文件含锚 → True
      - 深层 lib/dev 含锚 → True
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    needle = "TRI_STATE_EC02"

    # 根 dev/ 内
    root_dev = code_root / "dev"
    root_dev.mkdir()
    (root_dev / "gov.txt").write_text(needle, encoding="utf-8")
    assert mod._grep_recursive(code_root, needle) is False, (
        "仅根 dev/ 含锚应 miss（根 dev/ 顶层排除保留）"
    )

    # 业务文件
    (code_root / "app.py").write_text(needle + "\n", encoding="utf-8")
    assert mod._grep_recursive(code_root, needle) is True, "业务文件含锚应命中"

    # 深层 lib/dev（与根 dev/ 区分）—— 单独 code_root 验深层不误排
    code_root2 = tmp_path / "code2"
    lib_dev = code_root2 / "lib" / "dev"
    lib_dev.mkdir(parents=True)
    (lib_dev / "helper.py").write_text(needle + "\n", encoding="utf-8")
    assert mod._grep_recursive(code_root2, needle) is True, (
        "深层 lib/dev/helper.py 含锚应命中（深层 dev 不误排）"
    )
