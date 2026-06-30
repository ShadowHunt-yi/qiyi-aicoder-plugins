"""W27-S2 — M1 check_c 三机制（templates/ship-gate/qiyi-ship-gate.py）：
① 路径变量映射按作用域隔离（治 tmp_path 同名假阳 BLOCK·_collect_pathvar_meta:729 全树收集 bug）
② 嵌套 def 用 NodeVisitor 跳任意深度（_iter_direct_assigns ast.walk 下钻控制块内嵌套 def bug）
③ tests/ 判定逐段比较（_path_literals_in_tests_dir:714 子串 markers 误判 mytests/ bug）

机械绑 dev/W27/contract.yaml W27-S2-DP10/DP11/DP12 + AC-S2-9/10/11 + uat/W27-S2.md。
权威源：RFC v0.7 §1.4 M1（W26 实证 tmp_path 同名假阳 BLOCK）。

⛔ 铁律：禁 assert X or Y。测试法：造 .py 测试样张文件 → 真跑 _scan_shallow_asserts_py →
断言 hits 判定（真行为·非源码子串）。
"""
from __future__ import annotations

import importlib.util
import sys
import textwrap
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SHIP_GATE_PY = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


gate = _load_module(SHIP_GATE_PY, "_w27s2_ship_gate")


def _scan(tmp_path: Path, source: str) -> list:
    """写样张 .py 文件并真跑 _scan_shallow_asserts_py·返回 hits。"""
    f = tmp_path / "test_sample.py"
    f.write_text(textwrap.dedent(source), encoding="utf-8")
    return gate._scan_shallow_asserts_py(f)


def _hit_lines(hits: list) -> set:
    return {h["line"] for h in hits}


# ═════════════ AC-S2-9：DP10 M1① 路径变量映射按作用域隔离 ═════════════

def test_check_c_pathvar_scope_isolated(tmp_path):
    """AC-S2-9：验 M1①——跨函数同名路径变量（如 tmp_path 下同名 target）不再互相覆盖致
    假阳 BLOCK·作用域隔离后各函数判定独立（独立断言原假阳样例转 pass + 真浅断言仍报·禁 or）。"""
    # W26 实证形态：两个测试函数同名路径变量 target——A 指 .md（文档·应放行）·
    # B 指 .py（生产源码·应判浅）。全树收集时后绑 B(.py) 覆盖 A 的 (.md) →
    # A 的文档子串断言被误判 source → 假阳 BLOCK。
    source = """
    def test_a(tmp_path):
        target = tmp_path / "doc.md"
        src = target.read_text()
        assert "DOC_TOKEN" in src      # L5：.md 文档来源 → 应放行（文档型验收）

    def test_b(tmp_path):
        target = tmp_path / "prod.py"
        src = target.read_text()
        assert "CODE_TOKEN" in src     # L10：.py 生产源码 → 应判浅（仍报）
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    # ── 断言 1（假阳消除）：test_a 的 .md 文档断言（L5）不再被同名 .py 定义污染判浅 ──
    assert 5 not in lines, (
        "M1①：test_a 的 .md 文档子串断言不得因 test_b 同名 target(.py) 覆盖而假阳 BLOCK"
        "（路径变量映射须按作用域隔离·全树收集 bug）")
    # ── 断言 2（真浅断言仍报）：test_b 的 .py 生产源码子串断言仍判浅 ──
    assert 10 in lines, (
        "M1①：test_b 的 .py 生产源码子串断言必须仍判浅（隔离不放水·真问题仍报）")


def test_check_c_pathvar_module_level_still_visible(tmp_path):
    """M1① 兼容边界：模块级路径定义对函数作用域可见（函数内 read_text 模块级 .md 路径变量
    → 仍放行）+ 函数级同名定义覆盖模块级（最近作用域优先）（独立断言）。"""
    # 样张行号基准修正（RED 基准缺陷·非弱化）：本样张断言/注释按「无首空行」计行（L6/L11），
    # 原 `"""` 后换行使 AST 实际行号整体 +1（assert 落 7/12·行 11 无 Assert 节点·断言
    # 数学上不可满足）。加 `\` 续行对齐作者行号意图·断言原文零改动。
    source = """\
    from pathlib import Path
    DOC_PATH = Path("guide") / "manual.md"

    def test_uses_module_level():
        src = DOC_PATH.read_text()
        assert "SECTION" in src        # L6：模块级 .md 定义可见 → 放行

    def test_overrides_locally(tmp_path):
        DOC_PATH = tmp_path / "prod.py"
        src = DOC_PATH.read_text()
        assert "TOKEN" in src          # L11：函数级 .py 覆盖模块级 .md → 判浅
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    assert 6 not in lines, (
        "M1①：模块级 .md 路径定义对函数可见 → 文档断言放行（隔离不丢模块级可见性）")
    assert 11 in lines, (
        "M1①：函数级同名 .py 定义覆盖模块级 .md（最近作用域优先）→ 判浅")


# ═════════════ AC-S2-10：DP11 M1② 嵌套 def NodeVisitor 任意深度 ═════════════

def test_check_c_nested_def_any_depth(tmp_path):
    """AC-S2-10：验 M1②——嵌套 def 任意深度（≥2 层）内变量来源判定正确·NodeVisitor
    不漏不串（独立断言深层嵌套样例判定 + 外层不被污染·禁 or）。"""
    # 外层先定义 src(.md)·控制块（with）内嵌套 def 的 src(.py) 不得污染外层判定。
    # 现状 bug：_iter_direct_assigns 对非 def 语句用 ast.walk 下钻 → with 块内嵌套 def 的
    # Assign 混进外层作用域 → 后绑 .py 覆盖外层 .md → 外层文档断言假阳。
    # 样张行号基准修正（RED 基准缺陷·非弱化）：断言/注释按「无首空行」计行（L9/L10），
    # 加 `\` 续行对齐（详见 test_check_c_pathvar_module_level_still_visible 同款说明）。
    source = """\
    def test_outer(tmp_path):
        src = (tmp_path / "doc.md").read_text()
        class _Ctx:
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with _Ctx():
            def inner():
                src = (tmp_path / "prod.py").read_text()
                assert "DEEP_TOKEN" in src    # L9：inner 作用域 .py → 判浅
        assert "OUTER_TOKEN" in src           # L10：外层 .md → 放行（不被 inner 污染）
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    # ── 断言 1（外层不被污染）：外层 .md 文档断言放行 ──
    assert 10 not in lines, (
        "M1②：控制块内嵌套 def 的 .py 赋值不得污染外层作用域判定"
        "（外层 src=.md 应放行·NodeVisitor 任意深度跳嵌套 def）")
    # ── 断言 2（深层判定正确）：inner 作用域 .py 断言仍判浅（不漏）──
    assert 9 in lines, (
        "M1②：嵌套 def 内 .py 生产源码子串断言必须仍判浅（跳过≠漏判·inner 自身作用域正确）")


def test_check_c_nested_def_two_levels(tmp_path):
    """M1② ≥2 层嵌套：def→def→def 深层变量判定正确 + 各层互不串（独立断言）。"""
    # 样张行号基准修正（RED 基准缺陷·非弱化）：断言/注释按「无首空行」计行（L6/L8），
    # 加 `\` 续行对齐（详见 test_check_c_pathvar_module_level_still_visible 同款说明）。
    source = """\
    def test_top(tmp_path):
        src = (tmp_path / "top.md").read_text()
        def mid():
            def deep():
                src = (tmp_path / "deep.py").read_text()
                assert "DEEP" in src      # L6：deep 作用域 .py → 判浅
            return deep
        assert "TOP" in src               # L8：top 作用域 .md → 放行
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    assert 6 in lines, "M1②：两层嵌套 deep 作用域 .py 断言判浅（任意深度不漏）"
    assert 8 not in lines, "M1②：top 作用域 .md 断言放行（深层定义不上串）"


# ═════════════ AC-S2-11：DP12 M1③ tests/ 判定逐段比较 ═════════════

def test_check_c_tests_dir_segment_compare(tmp_path):
    """AC-S2-11：验 M1③——tests/ 判定逐段比较：路径段 == tests 才认定（独立断言 tests/
    真命中 + 形似子串目录如 mytests/integration_tests 不误判·禁 or）。"""
    # 现状 bug：joined 子串匹配 "tests/" → "mytests/foo.py" 含子串 "tests/" → 误判测试
    # 结构型放行 → 生产 .py 子串断言被误放行（假阴）。
    source = """
    def test_mytests_dir(tmp_path):
        src = (tmp_path / "mytests" / "prod.py").read_text()
        assert "TOKEN_MY" in src          # L4：mytests/ ≠ tests/ → 生产 .py → 判浅

    def test_integration_tests_dir(tmp_path):
        src = (tmp_path / "integration_tests" / "prod.py").read_text()
        assert "TOKEN_IT" in src          # L8：integration_tests/ ≠ tests/ → 判浅

    def test_real_tests_dir(tmp_path):
        src = (tmp_path / "tests" / "W21-S6" / "test_x.py").read_text()
        assert "def test_guard" in src    # L12：真 tests/ 段 → 测试结构型 → 放行
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    # ── 断言 1：mytests/ 不误判（含 "tests/" 子串但路径段 != tests → 判浅）──
    assert 4 in lines, (
        "M1③：mytests/ 下生产 .py 子串断言必须判浅（'tests/' 子串匹配误放行 bug·逐段比较治根）")
    # ── 断言 2：integration_tests/ 不误判 ──
    assert 8 in lines, (
        "M1③：integration_tests/ 下生产 .py 子串断言必须判浅（形似子串目录不误判）")
    # ── 断言 3：真 tests/ 段仍放行（测试结构型·验测试代码怎么写）──
    assert 12 not in lines, (
        "M1③：真 tests/ 路径段下 .py 读取仍放行（测试结构型口径保留·逐段比较不误伤）")


def test_check_c_tests_dir_function_level():
    """M1③ 函数级：_path_literals_in_tests_dir 逐段判定——整串 'a/tests/b.py' True /
    'a/mytests/b.py' False / 分段构造 'tests' 段 True（独立断言三形态）。"""
    import ast

    def _value_of(expr: str) -> ast.AST:
        return ast.parse(expr, mode="eval").body

    assert gate._path_literals_in_tests_dir(_value_of("Path('a/tests/b.py')")) is True, (
        "M1③：整串含独立 tests 段 → True")
    assert gate._path_literals_in_tests_dir(_value_of("Path('a/mytests/b.py')")) is False, (
        "M1③：mytests 段 != tests → False（子串匹配 bug 治根）")
    assert gate._path_literals_in_tests_dir(_value_of("Path('integration_tests/x.py')")) is False, (
        "M1③：integration_tests 段 != tests → False")
    assert gate._path_literals_in_tests_dir(
        _value_of("ROOT / 'tests' / 'W21-S6' / 'f.py'")) is True, (
        "M1③：分段构造独立 'tests' 段 → True（既有形态保留）")


# ═════════════ round2 #D：M1① 回归边界——enclosing 闭包层路径变量可见 ═════════════

def test_check_c_enclosing_closure_pathvar_visible(tmp_path):
    """round2 #D（triage medium·M1① 回归边界）：外层函数局部路径变量 + 嵌套 def 内裸名
    read_text（Python 闭包可见性）——现两层可见性（模块级+当前作用域直属）漏 enclosing 层 →
    变量缺映射 → 文档后缀断言假阳 BLOCK（M1① 立项就是治假阳·不能留新假阳路径）。
    修法 = 作用域查找三层链（self → enclosing 函数链 → module）。
    同时验兄弟函数仍隔离不串（逐项独立断言·禁 or）。"""
    # 样张行号按「无首空行」计行（`\\` 续行·与本文件其余样张同基准）。
    source = """\
    def test_outer(tmp_path):
        doc_path = tmp_path / "guide.md"
        def check_inner():
            src = doc_path.read_text()
            assert "## 章节" in src       # L5：enclosing 的 .md 路径经闭包可见 → 放行
        check_inner()

    def test_sibling(tmp_path):
        doc_path = tmp_path / "prod.py"
        src = doc_path.read_text()
        assert "def foo" in src           # L11：兄弟函数自己的 .py → 判浅（不被上面 .md 串）
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    # ── 断言 1（假阳消除）：嵌套 def 经 enclosing 链看见 doc_path=.md → 文档断言放行 ──
    assert 5 not in lines, (
        "#D：嵌套 def 内裸名 read_text 须经 enclosing 函数链看见外层 doc_path(.md) → 放行"
        "（两层可见性漏闭包层 → 缺映射 fallback 白名单假阳 BLOCK）")
    # ── 断言 2（兄弟隔离不串·liveness 控制）：sibling 自己的 .py 判定独立·仍判浅 ──
    assert 11 in lines, (
        "#D：兄弟函数自己的 .py 子串断言必须仍判浅（enclosing 链不含兄弟·隔离不串·"
        "同时防扫描空转假绿）")


def test_check_c_enclosing_chain_nearest_wins(tmp_path):
    """round2 #D 链深 ≥2 + 最近作用域优先：祖父层 .py 被中间层 .md 同名覆盖·最深层 def
    经两级闭包链取最近定义（mid 的 .md）→ 放行；liveness 控制断言防空转假绿
    （逐项独立断言·禁 or）。"""
    source = """\
    def test_grand(tmp_path):
        doc_path = tmp_path / "a.py"
        def mid():
            doc_path = tmp_path / "b.md"
            def deep():
                src = doc_path.read_text()
                assert "MID" in src       # L7：最近 enclosing（mid 的 .md）优先祖父 .py → 放行
            return deep
        return mid

    def test_liveness(tmp_path):
        src = (tmp_path / "x.py").read_text()
        assert "ALIVE" in src             # L13：liveness 控制·真 .py 判浅（防扫描空转假绿）
    """
    hits = _scan(tmp_path, source)
    lines = _hit_lines(hits)

    # ── 断言 1（链深 ≥2 + 最近优先）：deep 经链取 mid 的 .md（非祖父 .py·非缺映射）→ 放行 ──
    assert 7 not in lines, (
        "#D：两级闭包链上最近 enclosing（mid .md）必须优先于祖父（.py）·deep 的文档断言放行"
        "（链查找顺序 = self → 内层 enclosing → 外层 enclosing → module）")
    # ── 断言 2（liveness 控制）：平级真 .py 断言仍判浅 ──
    assert 13 in lines, (
        "#D：liveness 控制——真 .py 子串断言仍判浅（防『扫描返回空』vacuous 假绿）")
