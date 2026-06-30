"""TDD W17-S3 — 门禁 check_b/check_d 路径重写 + RECURSIVE_EXCLUDE_DIRS + .gitignore 双轨 + tests 移出成品边界.

绑 contract.yaml design_points D8/D9/D10/D11/D12/D13（story=W17-S3）+ acceptance test_w17_s3_*.

S3 目标态（RFC §6 门禁影响面表 + 决策 D4A/D5A）：
  - check_b evidence 目录   : {artifact_root}/.evidence/{story}/  →  {artifact_root}/subagent-share/{story}/generator/evidence/（D8）
  - check_d review 目录     : {artifact_root}/.review/{story}/    →  {artifact_root}/subagent-share/{story}/reviewer/（D9）
  - RECURSIVE_EXCLUDE_DIRS  : 加 "dev" 排除整个 dev/ 新结构（D10/D11）
  - contract_self           : 随 dev/ 更新（D11）
  - .gitignore              : 双轨——排除 dev/（D12）+ 保留散落项（开发仓 P1 现状兼容）
  - tests 移出成品边界      : marketplace 成品边界 = SKILL.md/checks/selftest.py/templates，tests 归 dev/tests/（D13）

按 TDD 纪律：RED → GREEN → 重构。
fixture 构造 dev/subagent-share/{story}/{agent}/ 结构验改后门禁读对（自举关键：
worktree ship-gate 改后 ≠ v2.8.0 基线，本测试集即新基线的回归网）。
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path


# tests/W17-S3/ → parents[2] = skill 仓根（skills/qiyi-aicoder-env）
REPO_ROOT = Path(__file__).resolve().parents[2]
SHIP_GATE_TPL = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
GITIGNORE = REPO_ROOT / ".gitignore"
MARKETPLACE_GATE = REPO_ROOT / "checks" / "marketplace_publish_gate.py"
SELFTEST = REPO_ROOT / "selftest.py"


def _load_ship_gate_module():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本，非 home 副本）."""
    mod_name = "qiyi_ship_gate_w17s3"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE_TPL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_evidence(artifact_root: Path, story: str, names: list[str]) -> Path:
    """在 D8 目标位 subagent-share/{story}/generator/evidence/ 落非空证据，返回该目录."""
    ev_dir = artifact_root / "subagent-share" / story / "generator" / "evidence"
    ev_dir.mkdir(parents=True)
    for i, n in enumerate(names):
        (ev_dir / n).write_text(f"evidence-{i}-{n}", encoding="utf-8")
    return ev_dir


def _make_reviews(artifact_root: Path, story: str,
                  verdicts: dict[str, str]) -> Path:
    """在 D9 目标位 subagent-share/{story}/reviewer/ 落 3 路 findings.json，返回该目录.

    verdicts: {filename_stem: verdict} 例 {"path1":"approved", ...}.
    """
    rv_dir = artifact_root / "subagent-share" / story / "reviewer"
    rv_dir.mkdir(parents=True)
    for stem, verdict in verdicts.items():
        route = stem.split("_round")[0]
        (rv_dir / f"{stem}.json").write_text(
            json.dumps({"verdict": verdict, "route": route}), encoding="utf-8"
        )
    return rv_dir


def _make_contract_for_story(artifact_root: Path, story: str,
                             grep: str, code_rel_file: str) -> Path:
    """在 artifact_root（= dev/）落最小 contract.yaml，含一条命中 design_point."""
    contract = artifact_root / "contract.yaml"
    contract.write_text(
        "design_points:\n"
        f"  - id: DP-1\n"
        f"    grep: '{grep}'\n"
        f"    story: {story}\n"
        f"    file: {code_rel_file}\n",
        encoding="utf-8",
    )
    return contract


# ─────────────────────────────────────────────────────────────────
# UAT-S3-2 · D8 check_b evidence 迁 subagent-share/{story}/generator/evidence/
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_check_b_evidence_in_subagent_share(tmp_path):
    """check_b evidence 目录拼接为 dev/subagent-share/{story}/generator/evidence/（D8）；
    读到 ≥3 份非空证据时 verdict=pass；不再读旧 .evidence/{story}/ 路径.

    asserts（contract acceptance test_w17_s3_check_b_evidence_in_subagent_share）：
      - check_b evidence 目录拼接为 dev/subagent-share/{story}/generator/evidence/
      - check_b 读到至少 3 份非空证据时 verdict 为 pass
      - check_b 不再读旧 artifact_root/.evidence/{story}/ 路径
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    art_root = tmp_path / "dev"  # artifact_root 默认 dev/
    code_root.mkdir()
    art_root.mkdir()
    story = "W17X"

    # 目标位落 3 份真证据
    ev_dir = _make_evidence(art_root, story, ["a.txt", "b.txt", "c.txt"])
    # 同时在旧位塞「足量诱饵证据」——若 check_b 仍读旧位会误判通过 / 误把这些当证据
    old_ev = art_root / ".evidence" / story
    old_ev.mkdir(parents=True)
    (old_ev / "decoy1.txt").write_text("decoy", encoding="utf-8")
    (old_ev / "decoy2.txt").write_text("decoy", encoding="utf-8")
    (old_ev / "decoy3.txt").write_text("decoy", encoding="utf-8")

    result = mod.check_b_evidence(story, code_root, art_root)
    samples = result.samples

    # 断言①：verdict pass（目标位 3 份非空）
    assert result.passed is True, f"目标位 3 份证据应 pass：{samples}"
    assert result.metric == 3, f"应数到目标位 3 份，实际 {result.metric}"
    # 断言②：读的是目标位（subagent-share/.../generator/evidence），含完整 D8 路径段
    ev_dir_str = samples.get("evidence_dir", "")
    assert "subagent-share" in ev_dir_str, f"evidence_dir 应含 subagent-share：{ev_dir_str}"
    assert f"{story}" in ev_dir_str, f"evidence_dir 应含 story={story}：{ev_dir_str}"
    assert "generator" in ev_dir_str, f"evidence_dir 应含 generator 段：{ev_dir_str}"
    assert "evidence" in ev_dir_str, f"evidence_dir 应含 evidence 段：{ev_dir_str}"
    assert ev_dir_str == str(ev_dir), f"evidence_dir 应等于 D8 目标位：{ev_dir_str} != {ev_dir}"
    # 断言③：不再读旧 .evidence 位（诱饵文件名不出现在 files）
    files = samples.get("files", [])
    assert "decoy1.txt" not in files, f"check_b 不应读旧 .evidence/ 诱饵：files={files}"
    assert set(files) == {"a.txt", "b.txt", "c.txt"}, f"应只含目标位 3 份：{files}"


def test_w17_s3_check_b_missing_subagent_share_dir_fails(tmp_path):
    """目标位 subagent-share/.../generator/evidence/ 缺失时 check_b fail（fail-closed）.

    防回退：即使旧 .evidence/{story}/ 有足量证据，目标位缺失仍须 fail（证明只看目标位）.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    art_root = tmp_path / "dev"
    code_root.mkdir()
    art_root.mkdir()
    story = "W17Y"
    # 只在旧位塞证据，目标位完全不建
    old_ev = art_root / ".evidence" / story
    old_ev.mkdir(parents=True)
    for n in ("a.txt", "b.txt", "c.txt"):
        (old_ev / n).write_text("x", encoding="utf-8")

    result = mod.check_b_evidence(story, code_root, art_root)
    assert result.passed is False, "目标位缺失应 fail（不回退读旧 .evidence/）"
    expected = result.samples.get("expected_path", "")
    assert "subagent-share" in expected, f"expected_path 应指向 subagent-share 目标位：{expected}"
    assert "generator" in expected, f"expected_path 应含 generator 段：{expected}"


# ─────────────────────────────────────────────────────────────────
# UAT-S3-3 · D9 check_d review 迁 subagent-share/{story}/reviewer/
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_check_d_review_in_subagent_share(tmp_path):
    """check_d review 目录拼接为 dev/subagent-share/{story}/reviewer/（D9）；读 3 路 findings.json，
    verdict 词表常量驱动校验通过时 verdict=pass；不再读旧 .review/{story}/ 路径.

    asserts（contract acceptance test_w17_s3_check_d_review_in_subagent_share）：
      - check_d review 目录拼接为 dev/subagent-share/{story}/reviewer/
      - check_d 读 dev/subagent-share/{story}/reviewer/*.json 三路 findings
      - check_d verdict 词表常量驱动校验通过时 verdict 为 pass
      - check_d 不再读旧 artifact_root/.review/{story}/ 路径
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "dev"
    code_root = tmp_path / "code"
    art_root.mkdir()
    code_root.mkdir()
    story = "W17Z"

    # 目标位 3 路 approved
    rv_dir = _make_reviews(art_root, story,
                           {"path1": "approved", "path2": "approved",
                            "path3": "approved"})
    # 旧位塞 changes_requested 诱饵——若仍读旧位会被污染 fail
    old_rv = art_root / ".review" / story
    old_rv.mkdir(parents=True)
    (old_rv / "path1.json").write_text(
        json.dumps({"verdict": "changes_requested", "route": "path1"}),
        encoding="utf-8")

    result = mod.check_d_review_pass(story, code_root, art_root)
    samples = result.samples

    # 断言①：3 路 approved → pass（证明读目标位、未被旧位污染）
    assert result.passed is True, f"目标位 3 路 approved 应 pass：{samples}"
    assert result.metric == 3, f"approved 计数应为 3，实际 {result.metric}"
    # 断言②：读的文件 = 目标位 3 路（按文件名核对，证明读 reviewer/*.json）
    review_files = samples.get("review_files", [])
    file_names = sorted(e.get("file") for e in review_files if "file" in e)
    assert file_names == ["path1.json", "path2.json", "path3.json"], (
        f"应读目标位 3 路 findings.json：{file_names}"
    )
    # 断言③：verdict 词表常量同源输出（H6 三处引用）
    assert samples.get("valid_verdicts") == ["approved", "changes_requested"], (
        f"valid_verdicts 词表常量应同源：{samples.get('valid_verdicts')}"
    )
    assert samples.get("approved_verdict_const") == "approved", (
        f"approved_verdict_const 应为 approved：{samples.get('approved_verdict_const')}"
    )


def test_w17_s3_check_d_missing_reviewer_dir_fails(tmp_path):
    """目标位 subagent-share/.../reviewer/ 缺失时 check_d fail（fail-closed · 不回退旧 .review/）.

    旧 .review/{story}/ 即使全 approved，目标位缺失仍须 fail.
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "dev"
    code_root = tmp_path / "code"
    art_root.mkdir()
    code_root.mkdir()
    story = "W17W"
    old_rv = art_root / ".review" / story
    old_rv.mkdir(parents=True)
    for n in ("path1", "path2", "path3"):
        (old_rv / f"{n}.json").write_text(
            json.dumps({"verdict": "approved", "route": n}), encoding="utf-8")

    result = mod.check_d_review_pass(story, code_root, art_root)
    assert result.passed is False, "目标位缺失应 fail（不回退读旧 .review/）"
    expected = result.samples.get("expected_path", "")
    assert "subagent-share" in expected, f"expected_path 应指向 subagent-share：{expected}"
    assert "reviewer" in expected, f"expected_path 应含 reviewer 段：{expected}"


# ─────────────────────────────────────────────────────────────────
# UAT-S3-4 · D10/D11 RECURSIVE_EXCLUDE_DIRS 加 dev/
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_recursive_exclude_dirs_contains_dev():
    """dev/ 排除从「裸名全树」改为「项目根顶层定位」（round2 EC-02 治根推翻 round1 D10/D11）.

    round1 设计把 'dev' 放进 RECURSIVE_EXCLUDE_DIRS（裸名全树排除）；EC-02 finding 证实这会
    静默跳过业务项目深层 src/dev、frontend/dev → check_a 递归全扫漏命中假阴。治根后 dev 移到
    TOP_LEVEL_ONLY_EXCLUDE_DIRS 仅在 code_root 顶层排除（根 dev/ 排除、深层 src/dev 保留）。

    asserts：
      - dev 不在裸名全树排除集 RECURSIVE_EXCLUDE_DIRS（已移出）
      - dev 在顶层定位排除集 TOP_LEVEL_ONLY_EXCLUDE_DIRS（根 dev/ 仍排除）
      - .git / node_modules 仍在裸名全树排除集（不回退既有保护）
    """
    mod = _load_ship_gate_module()
    excl = mod.RECURSIVE_EXCLUDE_DIRS
    assert "dev" not in excl, (
        f"裸名 dev 应移出 RECURSIVE_EXCLUDE_DIRS（EC-02：改顶层定位排除）：{excl}"
    )
    top = mod.TOP_LEVEL_ONLY_EXCLUDE_DIRS
    assert "dev" in top, (
        f"dev 应在 TOP_LEVEL_ONLY_EXCLUDE_DIRS 顶层定位排除（根 dev/ 仍排除）：{top}"
    )
    # 仍保留对 .git / node_modules 的裸名全树排除（不回退既有保护）
    assert ".git" in excl, f"应保留 .git 裸名全树排除：{excl}"
    assert "node_modules" in excl, f"应保留 node_modules 裸名全树排除：{excl}"


def test_w17_s3_recursive_scan_skips_dev_dir(tmp_path):
    """递归全扫不把 dev/ 内产物当业务代码误扫（D10/D11 行为验证）.

    场景：grep 锚字面只出现在 dev/ 内的开发治理文件 → 递归全扫应 miss（被排除）；
         同一锚出现在 code_root 业务文件 → 命中.

    asserts：
      - 递归全扫不把 dev/ 内产物当业务代码误扫
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    # dev/ 内开发治理产物含 needle —— 应被排除不计命中
    dev_dir = code_root / "dev"
    (dev_dir / "subagent-share" / "W17A" / "generator" / "evidence").mkdir(parents=True)
    (dev_dir / "subagent-share" / "W17A" / "generator" / "evidence" / "ev.txt").write_text(
        "NEEDLE_W17S3_UNIQUE", encoding="utf-8"
    )
    # case A：needle 只在 dev/ 内 → 递归扫应 miss（dev/ 被排除）
    assert mod._grep_recursive(code_root, "NEEDLE_W17S3_UNIQUE") is False, (
        "dev/ 内产物含锚不应被递归扫命中（dev/ 已排除）"
    )
    # case B：把同锚也放业务文件 → 命中（证明排除只针对 dev/，不殃及业务码）
    (code_root / "biz.py").write_text("NEEDLE_W17S3_UNIQUE\n", encoding="utf-8")
    assert mod._grep_recursive(code_root, "NEEDLE_W17S3_UNIQUE") is True, (
        "业务文件含锚应被递归扫命中（排除仅针对 dev/）"
    )


# ─────────────────────────────────────────────────────────────────
# UAT-S3-1 · D11 contract_self 路径随 dev/ 更新 + check_a 在 dev/ 结构 pass
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_check_a_contract_in_dev_structure_pass(tmp_path):
    """check_a 在 dev/ 结构下读 contract.yaml（artifact_root=dev/）并命中 pass.

    asserts（contract acceptance test_w17_s3_check_a_contract_in_dev）：
      - check_a 读 contract 路径为 artifact_root/contract.yaml（artifact_root 默认 dev/）
      - check_a 在 dev/ 结构下 verdict 为 pass
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    dev = code_root / "dev"
    dev.mkdir()
    # 业务文件含锚（file 字段定点搜命中）
    (code_root / "biz.py").write_text("CONTRACT_HIT_W17S3\n", encoding="utf-8")
    _make_contract_for_story(dev, "W17C", "CONTRACT_HIT_W17S3", "biz.py")

    result = mod.check_a_design_grep("W17C", code_root, dev)
    assert result.passed is True, f"dev/ 结构 check_a 应 pass：{result.samples}"
    assert result.metric >= 0.95, f"命中率应 ≥ 0.95：{result.metric}"


def test_w17_s3_contract_self_excluded_in_dev(tmp_path):
    """contract.yaml 自身在递归全扫中不被当业务文件误扫（contract_self 随 dev/ 更新 · D11）.

    场景：design_point 无 file 字段走递归全扫；contract.yaml（含 grep 锚字面本身）
    位于 dev/ 内 —— 既因 dev/ 排除、也因 contract_self 排除而不被命中（否则任何锚都自命中假绿）.

    asserts（contract acceptance test_w17_s3_check_a_contract_in_dev）：
      - contract_self 排除路径解析到 dev/contract.yaml 新位置
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    dev = code_root / "dev"
    dev.mkdir()
    # contract 无 file 字段 → 走递归全扫；grep 锚字面 = ZZZ_ONLY_IN_CONTRACT
    # 该锚只出现在 contract.yaml 自身（grep: 'ZZZ_ONLY_IN_CONTRACT'），业务码无
    contract = dev / "contract.yaml"
    contract.write_text(
        "design_points:\n"
        "  - id: DP-SELF\n"
        "    grep: 'ZZZ_ONLY_IN_CONTRACT'\n"
        "    story: W17SELF\n",
        encoding="utf-8",
    )
    result = mod.check_a_design_grep("W17SELF", code_root, dev)
    # contract 自身命中不算数 + dev/ 排除 → 唯一锚 miss → fail（命中率 0）
    assert result.passed is False, (
        f"锚只在 contract 自身时应 miss（contract_self + dev/ 双排除），不假绿：{result.samples}"
    )
    assert result.metric == 0.0, f"命中率应为 0（contract 自身不算命中）：{result.metric}"


# ─────────────────────────────────────────────────────────────────
# UAT-S3-5 · D12 .gitignore 双轨（排除 dev/ + 保留散落项）
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_gitignore_excludes_dev():
    """.gitignore 含 dev/ 排除项（D12 锚）+ 保留散落项（开发仓 P1 现状兼容 · Sky 拍板 A 双轨）.

    asserts（contract acceptance test_w17_s3_gitignore_excludes_dev）：
      - .gitignore 含 dev/ 排除项
    """
    text = GITIGNORE.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()
             and not ln.strip().startswith("#")]
    assert "dev/" in lines, f".gitignore 应含 dev/ 排除项（D12）：{lines}"
    # Sky 拍板 A 双轨：开发仓自身 P1 现状散落项保留（不删），保自身现状产物不暴露
    assert ".evidence/" in lines, f"双轨应保留 .evidence/ 散落项（P1 现状兼容）：{lines}"
    assert ".review/" in lines, f"双轨应保留 .review/ 散落项（P1 现状兼容）：{lines}"
    assert "contract.yaml" in lines, f"双轨应保留 contract.yaml 散落项：{lines}"
    assert "uat/" in lines, f"双轨应保留 uat/ 散落项：{lines}"
    assert "docs/" in lines, f"双轨应保留 docs/ 散落项：{lines}"


def test_w17_s3_gitignore_has_dual_track_comment():
    """.gitignore 含双轨说明注释（D12 双轨语义自文档化 · 防后人误删散落项）."""
    text = GITIGNORE.read_text(encoding="utf-8")
    assert "双轨" in text, f".gitignore 应含『双轨』注释说明保留散落项的理由：\n{text}"


# ─────────────────────────────────────────────────────────────────
# UAT-S3-5/6 · 成品边界 = SKILL.md/checks/selftest.py/templates，tests 移出
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_marketplace_product_boundary():
    """marketplace 成品边界 = SKILL.md / checks/ / selftest.py / templates/（RFC §10 UAT-4）.

    成品边界权威源（W27-S4 适配）= marketplace_publish_gate.py 结构断言——原权威源
    release_e2e_verify.py 已随 W12 评估族删除（零真跑·断言与生产相反），发布门禁改
    自含结构校验·其断言项即成品边界定义.

    asserts（contract acceptance test_w17_s3_gitignore_excludes_dev）：
      - marketplace 成品边界含 SKILL.md
      - marketplace 成品边界含 checks（核心引擎 qiyi_env_check.py 所在）
      - marketplace 成品边界含 selftest.py
      - marketplace 成品边界含 templates（ship-gate + agents 分发件所在）
    """
    text = MARKETPLACE_GATE.read_text(encoding="utf-8")
    assert "SKILL.md" in text, "成品边界应含 SKILL.md"
    assert '"checks"' in text, "成品边界应含 checks（结构断言锚 qiyi_env_check.py）"
    assert "selftest.py" in text, "成品边界应含 selftest.py"
    assert '"templates"' in text, "成品边界应含 templates（结构断言锚 ship-gate/agents）"


def test_w17_s3_tests_moved_out_of_product():
    """tests 移出成品边界到 dev/tests/（D5A/D13）——成品边界定义不再含 tests.

    成品边界（marketplace_publish_gate.py 结构断言·W27-S4 适配）= SKILL.md/checks/selftest.py/templates，
    不含 tests；.gitignore marketplace 成品边界注释亦不把 tests 列为成品；contract D13
    锚为 dev/tests/.

    asserts（contract acceptance test_w17_s3_tests_moved_out_of_product）：
      - tests 位于 dev/tests/（D13 锚）
    """
    # 成品边界权威源（W27-S4 适配）= marketplace_publish_gate.py 结构断言——不要求 tests/
    #   （原 release_e2e_verify.py 已删·发布门禁结构断言项中无 tests）
    mg = MARKETPLACE_GATE.read_text(encoding="utf-8")
    assert '"tests"' not in mg, (
        "marketplace_publish_gate 结构断言不应把 tests/ 列为发布包须含项（已移出成品边界）"
    )

    # .gitignore marketplace 成品边界注释行去 tests + 含 dev/tests/ 归属（D13 锚）
    gi = GITIGNORE.read_text(encoding="utf-8")
    assert "dev/tests/" in gi, (
        f".gitignore 应含 dev/tests/ 标注 tests 移出成品边界归 dev/（D13）：\n{gi}"
    )


def test_w17_s3_selftest_does_not_depend_on_tests_location():
    """selftest.py 不因 tests 位置变化失效（核查路径依赖 · UAT-S3-6）.

    selftest.py 以 ROOT=__file__.parent 锚 templates/checks/SKILL.md，零 tests/ 路径依赖.

    asserts（contract acceptance test_w17_s3_tests_moved_out_of_product）：
      - selftest.py 在 tests 移位后仍可运行（不因 tests 位置失效）
    """
    text = SELFTEST.read_text(encoding="utf-8")
    # selftest.py 不应硬编码 tests/ 目录路径（否则 tests 移位会失效）
    assert 'ROOT / "tests"' not in text, "selftest.py 不应硬依赖 tests/ 目录"
    assert 'ROOT / "tests" /' not in text, "selftest.py 不应硬依赖 tests/ 子路径"


def test_w17_s3_marketplace_gate_does_not_depend_on_tests_location():
    """marketplace_publish_gate.py 不因 tests 位置变化失效（UAT-S3-6）.

    marketplace_publish_gate.py（W27-S4 后自含结构校验）不硬依赖 tests/ 路径.

    asserts（contract acceptance test_w17_s3_tests_moved_out_of_product）：
      - marketplace_publish_gate.py 在 tests 移位后仍可运行（不因 tests 位置失效）
    """
    mg = MARKETPLACE_GATE.read_text(encoding="utf-8")
    assert 'SKILL_ROOT / "tests"' not in mg, "marketplace_publish_gate 不应硬依赖 tests/"


# ─────────────────────────────────────────────────────────────────
# UAT-S3-7 · 门禁 4 项全 pass（dev/ 新结构 full gate）
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_full_gate_pass(tmp_path):
    """门禁 check_a/b/c/d 在 dev/ 新结构下 AND 通过（full run_gate）.

    构造完整 dev/ 协同结构：
      code_root/biz.py            业务文件含 design 锚
      code_root/tests/W17F/test_x.py   非浅断言测试（check_c）
      code_root/dev/contract.yaml      design_point（file 定点搜命中）
      code_root/dev/subagent-share/W17F/generator/evidence/  3 份证据（check_b）
      code_root/dev/subagent-share/W17F/reviewer/*.json      3 路 approved（check_d）

    asserts（contract acceptance test_w17_s3_full_gate_pass）：
      - check_a verdict 为 pass
      - check_b verdict 为 pass
      - check_c verdict 为 pass
      - check_d verdict 为 pass
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    dev = code_root / "dev"
    dev.mkdir()
    story = "W17F"

    # check_a：业务文件含锚 + contract file 定点搜
    (code_root / "biz.py").write_text("FULL_GATE_W17S3\n", encoding="utf-8")
    _make_contract_for_story(dev, story, "FULL_GATE_W17S3", "biz.py")
    # check_b：目标位 3 份证据
    _make_evidence(dev, story, ["e1.txt", "e2.txt", "e3.txt"])
    # check_c：非浅断言测试（按 story 子目录 tests/{story}/）
    tdir = code_root / "tests" / story
    tdir.mkdir(parents=True)
    (tdir / "test_x.py").write_text(
        "def test_x():\n    text = 'hello'\n    assert 'hello' in text\n",
        encoding="utf-8",
    )
    # check_d：目标位 3 路 approved
    _make_reviews(dev, story,
                  {"path1": "approved", "path2": "approved", "path3": "approved"})

    payload = mod.run_gate(story, code_root, dev)
    checks = payload["checks"]
    assert checks["a"]["passed"] is True, f"check_a 应 pass：{checks['a']}"
    assert checks["b"]["passed"] is True, f"check_b 应 pass：{checks['b']}"
    assert checks["c"]["passed"] is True, f"check_c 应 pass：{checks['c']}"
    assert checks["d"]["passed"] is True, f"check_d 应 pass：{checks['d']}"
    assert payload["decision"] == "approved", f"全过应 approved：{payload['decision']}"


# ─────────────────────────────────────────────────────────────────
# design_point 锚自检（D8/D9/D10/D11/D12/D13 字面在目标载体存在）
# ─────────────────────────────────────────────────────────────────


def test_w17_s3_design_anchor_d8_d9_d10_d11_present_in_ship_gate():
    """ship-gate 含 D8/D9/D10/D11 目标态 grep 锚字面（contract design_points 自检）."""
    src = SHIP_GATE_TPL.read_text(encoding="utf-8")
    # D8：check_b evidence 目录目标拼接
    assert '"subagent-share" / story_id / "generator" / "evidence"' in src, (
        "D8 锚应在 ship-gate：check_b evidence 目录拼接"
    )
    # D9：check_d review 目录目标拼接
    assert '"subagent-share" / story_id / "reviewer"' in src, (
        "D9 锚应在 ship-gate：check_d review 目录拼接"
    )
    # D10：递归排除清单常量
    assert "RECURSIVE_EXCLUDE_DIRS" in src, "D10 锚 RECURSIVE_EXCLUDE_DIRS 应在 ship-gate"
    # D11：dev 段排除字面
    assert '"dev"' in src, "D11 锚 \"dev\" 排除字面应在 ship-gate"


def test_w17_s3_design_anchor_d12_d13_present_in_gitignore():
    """.gitignore 含 D12（dev/）+ D13（dev/tests/）目标态锚字面."""
    gi = GITIGNORE.read_text(encoding="utf-8")
    assert "dev/" in gi, "D12 锚 dev/ 应在 .gitignore"
    assert "dev/tests/" in gi, "D13 锚 dev/tests/ 应在 .gitignore"
