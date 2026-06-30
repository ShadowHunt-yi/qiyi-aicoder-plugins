"""W26-S2 — 门禁/评估机制修 + DR15 dev 骨架退役 + P2 全量兜底 + P11 哨兵隔离。

机械绑 dev/W26/contract.yaml design_points W26-S2-DP1~DP12 + acceptance AC-S2-1~11
+ uat/W26-S2.md。权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（本地镜像
dev/W26/docs/W26-RFC-v0.13.md·§3.2 P2/P11 实证 / §3.12 DR15）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
隔离：tmp_path + monkeypatch HOME·绝不碰真实环境。
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKS_DIR = SKILL_ROOT / "checks"
SHIP_GATE_PY = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
PLANNER_CHECK_PY = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-planner-check.py"
SELFTEST_PY = SKILL_ROOT / "selftest.py"

if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))
import qiyi_env_check as sec  # noqa: E402


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_gate = _load_module(SHIP_GATE_PY, "_w26s2_ship_gate")
_planner_check = _load_module(PLANNER_CHECK_PY, "_w26s2_planner_check")


# ───────────────────────── AC-S2-1：门禁 artifact-root 自动探测 per-W（P5/DR3）─────────────────────────

def test_artifact_root_autodetect_per_w(tmp_path):
    """AC-S2-1：门禁 autodetect_artifact_root 自动探测 dev/{W}·per-W 不再恒 fail（独立断言）。"""
    # 断言 1（独立·autodetect_artifact_root 函数存在）
    assert hasattr(_gate, "autodetect_artifact_root") and callable(_gate.autodetect_artifact_root), \
        "qiyi-ship-gate.py 须有 autodetect_artifact_root（P5·DR3·读 .rfc-approved STORY 推 dev/{W}）"

    # 断言 2（独立·读 .rfc-approved STORY 推 dev/{W} 路径）
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / ".rfc-approved").write_text(
        "RFC_URL=x\nSCENE=S2\nSTORY=W26\n", encoding="utf-8")
    detected = _gate.autodetect_artifact_root(proj)
    assert detected == proj / "dev" / "W26", \
        f"autodetect 应据 .rfc-approved STORY=W26 推 dev/W26·实际 {detected}"

    # 断言 3（独立·缺 .rfc-approved 时 fail-soft 回退 dev/ 根·不抛）
    proj2 = tmp_path / "proj2"
    proj2.mkdir()
    fallback = _gate.autodetect_artifact_root(proj2)
    assert fallback == proj2 / "dev", \
        f"缺 .rfc-approved 应 fail-soft 回退 dev/ 根·实际 {fallback}"


# ───────────────────────── AC-S2-2：gate flag 死常量删（P6）─────────────────────────

def test_gate_flag_dead_const_removed(tmp_path):
    """AC-S2-2：gate flag 双认死常量 GENERATOR_FLAG_NAMES_LEGACY 已删·check_b 按 evidence 目录件数判定。"""
    gate_src = SHIP_GATE_PY.read_text(encoding="utf-8")
    # 断言 1（独立·死常量 GENERATOR_FLAG_NAMES_LEGACY 已删）
    assert "GENERATOR_FLAG_NAMES_LEGACY" not in gate_src, \
        "GENERATOR_FLAG_NAMES_LEGACY 死常量须删（P6·根因 E·真双认消费方在 qiyi_env_check.CONVERGE_DEV_NEVER）"

    # 断言 2（独立·check_b 不引用 GENERATOR_FLAG_NAMES·不读 flag 名）
    check_b_src = inspect.getsource(_gate.check_b_evidence)
    assert "GENERATOR_FLAG_NAMES" not in check_b_src, \
        "check_b_evidence 不应引用 GENERATOR_FLAG_NAMES（按 evidence 目录件数判定·不读 flag 名）"

    # 断言 3（独立·真行为·round3 强化：跑 check_b 验它按 evidence 目录件数判定·非验源码含 iterdir）
    #   round3 改（DP5 本意·禁源码子串浅断言）：原 `assert "iterdir" in check_b_src` 只验 getsource
    #   源码含字符串「iterdir」（浅断言·没验真按件数判定）。改为**真造** evidence 目录放 N 件真证据·
    #   跑 check_b_evidence() 验 metric==件数 + passed 由件数≥3 决定（真行为·与 flag 名无关）。
    art = tmp_path / "dev" / "W26"
    ev = art / "subagent-share" / "W26-S2" / "generator" / "evidence"
    ev.mkdir(parents=True)
    # 放 3 件真证据（非空·非占位·非 .stale）→ 应 passed（件数判定·任意文件名·不依赖 flag 名）
    for i, fn in enumerate(("aaa.yaml", "bbb.log", "ccc.txt")):
        (ev / fn).write_text(f"evidence content {i}", encoding="utf-8")
    r3 = _gate.check_b_evidence("W26-S2", tmp_path, art)
    assert r3.metric == 3, \
        f"check_b 须按 evidence 目录件数判定（3 件真证据→metric==3·与 flag 名无关）·实际 {r3.metric}"
    assert r3.passed is True, "3 件真证据应 passed（件数≥3·按目录件数·非读 flag 名）"

    # 断言 4（独立·真行为·只 2 件真证据 + 1 空文件 + 1 占位 → 不足 3 件 fail·件数判定真生效）
    art2 = tmp_path / "dev2" / "W26"
    ev2 = art2 / "subagent-share" / "W26-S2" / "generator" / "evidence"
    ev2.mkdir(parents=True)
    (ev2 / "x.yaml").write_text("real", encoding="utf-8")
    (ev2 / "y.log").write_text("real", encoding="utf-8")
    (ev2 / "empty.txt").write_text("", encoding="utf-8")  # 空文件不计
    (ev2 / ".gitkeep").write_text("placeholder", encoding="utf-8")  # 占位不计
    r4 = _gate.check_b_evidence("W26-S2", art2.parent.parent / "dev2", art2)
    assert r4.metric == 2, \
        f"check_b 件数判定须排空文件/占位（2 真证据→metric==2·空+占位不计）·实际 {r4.metric}"
    assert r4.passed is False, "2 件真证据应 fail（件数<3·件数判定真生效·非源码含 iterdir）"


# ───────────────────────── AC-S2-3：selftest 7→11（P9）─────────────────────────

def test_selftest_covers_eleven():
    """AC-S2-3：selftest 校验项数对齐实际 agent 全集·术语统一 pack（独立断言）。

    W26-S2 原值 11（10 AGENTS_TEN + planner-reviewer）；W27-S4 删 2 个 rfc agent 后
    实际全集 = 9（7 核心 + orchestrator + planner-reviewer·名单 AGENTS_TEN→AGENTS_MANAGED）
    ——本守卫随生产名单同步（守「selftest 校全集非只 7」的本意·非守死数）。
    """
    st = _load_module(SELFTEST_PY, "_w26s2_selftest")
    selftest_src = SELFTEST_PY.read_text(encoding="utf-8")

    # 断言 1（独立·真行为·调 c_seven_agents() 验真校 agent 全集·非只 7·round3 强化）
    #   round3 改（DP5 本意·禁 or + 禁源码子串浅断言）：真调 c_seven_agents() 跑真校验·
    #   验回执 detail 含 checked={全集数}——证明它真按全集校 templates/agents/（真行为·非源码子串）。
    result = st.c_seven_agents()
    assert result["pass"] is True, \
        f"c_seven_agents() 真跑应 pass（templates/agents/ 全集 frontmatter 齐）·实际 {result}"
    assert f"checked={len(st.AGENTS_MANAGED)}" in result["detail"], \
        f"c_seven_agents() 须真校 agent 全集（AGENTS_MANAGED 全员·非只 7）·实际 detail={result['detail']}"
    assert "checked=7" not in result["detail"], \
        "c_seven_agents() 不得退回只校 7 核心（须校 MANAGED 全集）"

    # 断言 2（独立·真行为·名单对齐实际全集——AGENTS_MANAGED 常量真值·W27-S4 后 9）
    assert len(st.AGENTS_MANAGED) == 9, \
        "AGENTS_MANAGED 须 = 9（7 核心 + qiyi-orchestrator + qiyi-planner-reviewer·W27-S4 删 2 rfc 后）"
    assert "qiyi-orchestrator" in st.AGENTS_MANAGED
    assert "qiyi-planner-reviewer" in st.AGENTS_MANAGED

    # 断言 3（独立·术语统一 pack·selftest 无 sixpack 旧名活引用）
    active_old = [l.strip() for l in selftest_src.splitlines()
                  if ("six" + "pack") in l.lower() and not l.strip().startswith("#")]
    assert active_old == [], \
        f"selftest.py 术语须统一 pack·无 sixpack 旧名活引用·残留：{active_old[:5]}"


# ───────────────────────── AC-S2-4：planner-check grep 长串校验（P10）─────────────────────────

def test_grep_anchor_long_string_rejected():
    """AC-S2-4：planner-check 拦 grep 锚连写长串（多 token 连写报 fail·单 token 放行·独立断言）。"""
    # 断言 1（独立·_grep_anchor_too_long 函数存在）
    assert hasattr(_planner_check, "_grep_anchor_too_long") and callable(_planner_check._grep_anchor_too_long), \
        "qiyi-planner-check.py 须有 _grep_anchor_too_long（P10·grep 多 token 连写启发式）"

    # 断言 2（独立·多 token 连写长串 → 判 too_long）
    long_anchor = "PACK_RETIRED templates/pack check_pack repair_pack STAGE_USAGE_OLD"
    assert _planner_check._grep_anchor_too_long(long_anchor) is True, \
        "多 token 连写长串应判 too_long（P10·grep 锚连写明知会漂未拦）"

    # 断言 3（独立·单 token 正常锚 → 放行）
    assert _planner_check._grep_anchor_too_long("PACK_RETIRED") is False, \
        "单 token 正常锚应放行（不误伤合法 grep）"

    # 断言 4（独立·短中文锚放行·不误伤）
    assert _planner_check._grep_anchor_too_long("覆写") is False, \
        "短中文锚应放行（不误伤·CJK 锚 2 字已足够具体）"


# ───────────────────────── AC-S2-5：check_c 源码子串浅断言启发式（P12）─────────────────────────

def test_check_c_source_substring_shallow_assert(tmp_path):
    """AC-S2-5：check_c 识别「源码子串存在」浅断言启发式（in 源码字面量子串断言报浅·独立断言）。"""
    import ast

    # 断言 1（独立·_is_shallow_assert_ast 识别 `assert "literal" in source_var` 浅断言）
    src_substr = 'assert "PACK_RETIRED" in src_text'
    node = ast.parse(src_substr).body[0]
    is_shallow, tag = _gate._is_shallow_assert_ast(node)
    assert is_shallow is True, \
        "check_c 应识别「源码字面量子串 in 变量」浅断言（P12·根因 B·in 源码字面量子串断言报浅）"

    # 断言 2（独立·浅断言标签含 substring 子串·可观测类型）
    assert "substring" in tag, \
        f"源码子串浅断言标签应含 substring（实际 {tag}）"

    # 断言 2b（独立·浅断言标签含 source 子串·区分源码语义）
    assert "source" in tag, \
        f"源码子串浅断言标签应含 source（实际 {tag}）"

    # 断言 3（独立·真实业务断言不误报·assert func() == expected_dict）
    src_real = 'assert check_pack(biz)["status"] == "missing"'
    node_real = ast.parse(src_real).body[0]
    is_shallow_real, _ = _gate._is_shallow_assert_ast(node_real)
    assert is_shallow_real is False, \
        "真实业务断言（func()['key'] == 具体值）不应误报浅断言"

    # 断言 4（独立·变量 in 变量·非字面量子串·不误报）
    src_var = 'assert name in valid_names'
    node_var = ast.parse(src_var).body[0]
    is_shallow_var, _ = _gate._is_shallow_assert_ast(node_var)
    assert is_shallow_var is False, \
        "变量 in 变量（非字面量子串断言）不应误报（只拦字面量子串浅断言）"


# ───────────────────── AC-S2-5b：check_c 区分源码 vs 文档来源（P12·DP5 完善·round3 B2）─────────────────────

def test_check_c_distinguishes_source_vs_doc(tmp_path):
    """AC-S2-5b（round3 B2）：check_c 区分断言变量来源——源码(.py/getsource)子串判浅·文档(.md)子串放行。

    DP5 desc 本意「**源码**字面量子串」浅断言。文档型 DP（验 .md 含纪律文本）的子串验证是文档无
    可执行行为时的唯一可行验收·非浅断言→须放行。逐项独立断言·禁 or。
    """
    # ── 源码来源（.py read_text）子串断言 → 仍判浅 ──
    src_py = (
        "P = ROOT / 'qiyi_env_check.py'\n"
        "code = P.read_text()\n"
        "assert 'PACK_RETIRED' in code\n"
    )
    py_hits = _gate._scan_shallow_asserts_py_str(src_py) \
        if hasattr(_gate, "_scan_shallow_asserts_py_str") \
        else _scan_str_via_tmp(_gate, tmp_path, "src_py.py", src_py)
    # 断言 1（独立·源码来源 .py 子串断言判浅·DP5 本意不放过真源码浅断言）
    assert any(h["type"] == "shallow_source_substring" for h in py_hits), \
        "源码来源（.py read_text）字面量子串断言仍须判浅（DP5 本意·check_c 对真源码浅断言不放行）"

    # ── 文档来源（.md read_text）子串断言 → 放行（不判浅）──
    src_md = (
        "MD = ROOT / 'qiyi-evaluator.md'\n"
        "src = MD.read_text()\n"
        "assert '全量 pytest' in src\n"
    )
    md_hits = _scan_str_via_tmp(_gate, tmp_path, "src_md.py", src_md)
    # 断言 2（独立·文档来源 .md 子串断言放行·文档型 DP 唯一可行验收非浅断言）
    assert not any(h["type"] == "shallow_source_substring" for h in md_hits), \
        "文档来源（.md read_text）字面量子串断言须放行（文档无可执行行为·子串验证是唯一可行验收·非浅断言）"

    # ── inspect.getsource 来源 → 判浅（源码语义·DP5 本意）──
    src_getsrc = (
        "import inspect\n"
        "check_b_src = inspect.getsource(check_b_evidence)\n"
        "assert 'iterdir' in check_b_src\n"
    )
    getsrc_hits = _scan_str_via_tmp(_gate, tmp_path, "src_getsrc.py", src_getsrc)
    # 断言 3（独立·inspect.getsource 来源子串断言判浅·读源码语义）
    assert any(h["type"] == "shallow_source_substring" for h in getsrc_hits), \
        "inspect.getsource 来源字面量子串断言须判浅（读源码语义·DP5 本意源码子串浅断言）"

    # ── .txt 文档来源 → 放行（文档类后缀统一放行）──
    src_txt = (
        "T = ROOT / 'notes.txt'\n"
        "doc = T.read_text()\n"
        "assert 'keyword' in doc\n"
    )
    txt_hits = _scan_str_via_tmp(_gate, tmp_path, "src_txt.py", src_txt)
    # 断言 4（独立·.txt 文档来源子串断言放行·文档类后缀统一放行）
    assert not any(h["type"] == "shallow_source_substring" for h in txt_hits), \
        ".txt 文档来源字面量子串断言须放行（文档类后缀·非源码）"


def _scan_str_via_tmp(gate_mod, tmp_path, fname, code):
    """把代码串写临时 .py 文件·走 _scan_shallow_asserts_py 真扫·返回 hits（复用真扫描路径不另起炉灶）。"""
    f = tmp_path / fname
    f.write_text(code, encoding="utf-8")
    return gate_mod._scan_shallow_asserts_py(f)


# ───────── AC-S2-5c：check_c 作用域感知 + tests/.py 测试结构型放行（P12·DP5 round3 续完）─────────
def test_check_c_scope_aware_and_tests_py_allowed(tmp_path):
    """AC-S2-5c（round3 续）：check_c 识别须按函数作用域区分同名变量来源 + 放行 tests/ 下 .py 测试结构验证。

    DP5 本意「源码」=生产代码。两类合理验收须放行（非生产源码浅断言）：
      ① 文档型（.md/.txt）含纪律文本——子串验证是文档型 DP 唯一可行验收（已有 5b 覆盖单赋值）；
         本测试补「跨函数同名变量」（多函数各 src = X.read_text()·X 扩展名不同·须按各函数作用域独立
         判来源·不跨函数互相覆盖）——治真 bug：ast.walk 拍平作用域致 .md src 被后续 .py src 覆盖判 source。
      ② 测试结构型——src = tests/ 下 .py 测试文件 read_text（验测试代码怎么写·如哨兵函数存在）·非
         生产源码·放行。
    逐项独立断言·禁 or。
    """
    # ── 场景①：跨函数同名 src（.md 函数 vs 生产 .py 函数）须各自按作用域判来源 ──
    code_crossfn = (
        "from pathlib import Path\n"
        "MD = Path('a/qiyi-evaluator.md')\n"
        "PROD = Path('a/checks/qiyi_env_check.py')\n"
        "def test_doc():\n"
        "    src = MD.read_text()\n"
        "    assert '全量 pytest' in src\n"
        "def test_prod():\n"
        "    src = PROD.read_text()\n"
        "    assert 'PACK_RETIRED' in src\n"
    )
    cross_hits = _scan_str_via_tmp(_gate, tmp_path, "cross.py", code_crossfn)
    cross_shallow_lines = {h["line"] for h in cross_hits if h["type"] == "shallow_source_substring"}
    # 断言 1（独立·.md 函数内 src 子串断言放行·不被后续 .py 函数同名 src 覆盖判浅）
    assert 6 not in cross_shallow_lines, \
        "跨函数：.md 函数内 src 子串断言须放行（作用域感知·不被 .py 函数同名 src 覆盖判 source）"
    # 断言 2（独立·生产 .py 函数内 src 子串断言仍判浅·DP5 本意源码浅断言不放过）
    assert 9 in cross_shallow_lines, \
        "跨函数：生产 .py（checks/）函数内 src 子串断言仍须判浅（DP5 本意·作用域内独立判 source）"

    # ── 场景②：tests/ 下 .py 测试文件 read_text 子串断言放行（测试结构型·非生产源码）──
    code_teststruct = (
        "from pathlib import Path\n"
        "TEST_PY = Path('a/tests/W21-S6/test_baseline_converge.py')\n"
        "def test_sentinel_exists():\n"
        "    src = TEST_PY.read_text()\n"
        "    assert 'def test_w21_s6_isolation' in src\n"
    )
    ts_hits = _scan_str_via_tmp(_gate, tmp_path, "teststruct.py", code_teststruct)
    # 断言 3（独立·tests/ 下 .py 测试结构验证放行·非生产源码浅断言）
    assert not any(h["type"] == "shallow_source_substring" for h in ts_hits), \
        "tests/ 下 .py 测试文件 read_text 子串断言须放行（测试结构型·验测试怎么写·非生产源码·DP5 本意）"

    # ── 场景③：生产 .py（非 tests/）read_text 子串断言仍判浅（边界·确保放行只限 tests/ .py）──
    code_prod_py = (
        "from pathlib import Path\n"
        "PROD = Path('a/checks/qiyi_env_check.py')\n"
        "def test_prod_only():\n"
        "    src = PROD.read_text()\n"
        "    assert 'check_pack' in src\n"
    )
    prod_hits = _scan_str_via_tmp(_gate, tmp_path, "prodpy.py", code_prod_py)
    # 断言 4（独立·生产 .py read_text 子串断言仍判浅·放行只限 tests/ .py·不放过生产源码）
    assert any(h["type"] == "shallow_source_substring" for h in prod_hits), \
        "生产 .py（非 tests/·checks/）read_text 子串断言仍须判浅（边界·tests/.py 放行不外溢到生产源码）"


# ───────────────────────── AC-S2-6：repair_per_w_skeleton w_id 校验（P19）─────────────────────────

def test_per_w_skeleton_w_id_validation(tmp_path):
    """AC-S2-6：repair_per_w_skeleton w_id 纵深校验（合法 ^W\\d+$ 放行·非法/路径穿越拒绝·独立断言）。"""
    # 断言 1（独立·合法 w_id W26 放行·建 dev/W26/）
    proj = tmp_path / "proj"
    proj.mkdir()
    r = sec.repair_per_w_skeleton(proj, "W26")
    assert (proj / "dev" / "W26").is_dir(), "合法 w_id W26 应建 dev/W26/"
    assert r["status"] == "ok", "合法 w_id 应 status==ok"

    # 断言 2（独立·路径穿越 w_id 拒绝·不 mkdir 逃逸隔离·不在 proj 外建目录）
    proj2 = tmp_path / "proj2"
    proj2.mkdir()
    r2 = sec.repair_per_w_skeleton(proj2, "../escape")
    # 路径穿越被拒：proj2 外不建 escape 目录（防 mkdir 逃逸）
    assert not (tmp_path / "escape").exists(), \
        "路径穿越 w_id '../escape' 应被拒（防 mkdir 逃逸隔离·P19 纵深校验）"
    assert r2["status"] != "ok", \
        "非法 w_id 路径穿越应非 ok（fail-closed 拒绝·不建逃逸目录）"

    # 断言 3（独立·非 W 前缀 w_id 拒绝·防陈旧 .rfc-approved 取错 W）
    proj3 = tmp_path / "proj3"
    proj3.mkdir()
    r3 = sec.repair_per_w_skeleton(proj3, "EPIC-3")
    assert not (proj3 / "dev" / "EPIC-3").exists(), \
        "非 W 前缀 w_id 'EPIC-3' 应被拒（^W\\d+$ 校验·防取错 W）"
    assert r3["status"] != "ok", "非法 w_id 'EPIC-3' 应非 ok"

    # 断言 4（独立·子任务后缀 w_id 拒绝·W26-S1 不是合法 per-W 编号）
    proj4 = tmp_path / "proj4"
    proj4.mkdir()
    r4 = sec.repair_per_w_skeleton(proj4, "W26-S1")
    assert not (proj4 / "dev" / "W26-S1").exists(), \
        "子任务后缀 w_id 'W26-S1' 应被拒（^W\\d+$ 纯 W+数字·非子任务）"


# ───────────────────────── AC-S2-7：sprint-status 状态机推进（P22/DR4）─────────────────────────

def test_sprint_status_shipped_transition(tmp_path):
    """AC-S2-7：sprint-status 状态机 ship 时推 shipped（独立断言状态推进·非全程停 planned）。"""
    # 断言 1（独立·ship-gate 有 sprint-status 状态机推进函数）
    assert hasattr(_gate, "advance_sprint_status") and callable(_gate.advance_sprint_status), \
        "qiyi-ship-gate.py 须有 advance_sprint_status（P22·DR4·ship 时推 shipped）"

    # 断言 2（独立·ship 推进 planned → shipped）
    artifact_root = tmp_path / "dev" / "W26"
    artifact_root.mkdir(parents=True)
    sprint_file = artifact_root / "sprint-status.yaml"
    sprint_file.write_text(
        "sprint: W26\nstories:\n  - id: W26-S2\n    status: planned\n", encoding="utf-8")
    _gate.advance_sprint_status(artifact_root, "W26-S2", "shipped")
    updated = sprint_file.read_text(encoding="utf-8")
    assert "shipped" in updated, "sprint-status ship 后应含 shipped 状态（非全程停 planned）"

    # 断言 3（独立·只推进目标 story·不碰其它 story 状态）
    sprint_file.write_text(
        "sprint: W26\nstories:\n"
        "  - id: W26-S1\n    status: planned\n"
        "  - id: W26-S2\n    status: planned\n", encoding="utf-8")
    _gate.advance_sprint_status(artifact_root, "W26-S2", "shipped")
    updated2 = sprint_file.read_text(encoding="utf-8")
    # W26-S1 仍 planned（只推 W26-S2）
    lines = updated2.splitlines()
    s1_idx = next(i for i, l in enumerate(lines) if "W26-S1" in l)
    assert "planned" in lines[s1_idx + 1], "advance_sprint_status 只推目标 story·不碰其它 story 状态"


# ───────────────────────── AC-S2-8：DR15 dev 骨架退役 ─────────────────────────

def test_dev_skeleton_retire_top_level(tmp_path):
    """AC-S2-8：check_dev_skeleton 轻量化查 dev/ 根·DEV_SKELETON_SUBDIRS 顶层退役·run_check 6 维度契约保持。"""
    # 断言 1（独立·DEV_SKELETON_SUBDIRS 顶层骨架已退役·空 tuple 或删除）
    subdirs = getattr(sec, "DEV_SKELETON_SUBDIRS", None)
    assert not subdirs, \
        "DEV_SKELETON_SUBDIRS 顶层 staging/rfc-preview/subagent-share 应退役（DR15·空 tuple 或删除）"

    # 断言 2（独立·check_dev_skeleton 只查 dev/ 根存在性·有 dev/ 即 ok·不查顶层三子目录）
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "dev").mkdir()  # 只建 dev/ 根·不建顶层三子目录
    rep = sec.check_dev_skeleton(proj)
    assert rep["status"] == "ok", \
        "check_dev_skeleton 应只查 dev/ 根存在性（DR15·有 dev/ 即 ok·不查顶层三子目录）"

    # 断言 3（独立·dev/ 根缺 → missing）
    proj2 = tmp_path / "proj2"
    proj2.mkdir()
    rep2 = sec.check_dev_skeleton(proj2)
    assert rep2["status"] == "missing", "dev/ 根缺应 missing"

    # 断言 4（独立·repair_dev_skeleton 只建 dev/ 根·不建顶层三子目录）
    proj3 = tmp_path / "proj3"
    proj3.mkdir()
    sec.repair_dev_skeleton(proj3)
    assert (proj3 / "dev").is_dir(), "repair_dev_skeleton 应建 dev/ 根"
    # 顶层三子目录不再建（DR15 退役·per-W 子结构由 repair_per_w_skeleton 建）
    assert not (proj3 / "dev" / "staging").exists(), \
        "repair_dev_skeleton 不应建顶层 staging（DR15 退役·per-W 子结构由 5b 建）"
    assert not (proj3 / "dev" / "rfc-preview").exists(), \
        "repair_dev_skeleton 不应建顶层 rfc-preview（DR15 退役）"

    # 断言 5（独立·run_check 6 维度契约保持·枚举键集合相等·AC-S2-8 triage 跟进项）
    proj4 = tmp_path / "proj4"
    proj4.mkdir()
    (proj4 / "dev").mkdir()
    checks = sec.run_check(proj4)
    items = {c["item"] for c in checks}
    expected = {"CLAUDE.md", "BMAD", "prompts_hook", "pack", "dev_skeleton", "global_identity"}
    assert items == expected, \
        f"run_check 6 维度契约须保持（枚举键集合相等·DR15 不破 6 项结构）·实际 {items}"
