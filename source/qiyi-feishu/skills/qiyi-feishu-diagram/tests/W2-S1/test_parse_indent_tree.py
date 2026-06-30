"""W2-S1 缩进树解析器 parse_indent_tree 单测（RFC §1.6.4 语法各情况）。

AC1 缩进层级 → 父子关系（depth = 父 depth+1）
AC2 `名称 [标注]` 拆 name + annotation；无 [标注] 时 annotation 为空
AC3 冒号结尾节点带逐行缩进子节点
AC4 合并行 `[叶1, 叶2 [标注], ...]` 展开为多叶子，各带 annotation
"""
import mindmap_gen as mg

# §1.6.4 示例预算树片段（冒号结尾 + 内部子 + 合并行叶子）
SAMPLE = """\
示例公司 [汇总]:
  营销中心 [利润]: [华东区 [利润], 华南区 [利润]]
  研发中心 [成本]
  财务部 [费用]"""

# 多层逐行缩进树（验 depth 映射 + 冒号子节点）
DEEP = """\
集团:
  中心A:
    部门A1
    部门A2 [张三]
  中心B [李四]"""


def _by_name(nodes, name):
    """递归找首个 name 匹配的节点。"""
    for n in nodes:
        if n.name == name:
            return n
        hit = _by_name(n.children, name)
        if hit is not None:
            return hit
    return None


# ── AC1 缩进层级 → 父子关系 ──
def test_parse_indent_tree_depth_mapping():
    roots = mg.parse_indent_tree(DEEP)
    assert len(roots) == 1
    root = roots[0]
    assert root.name == "集团"
    assert root.depth == 0
    ca = _by_name(roots, "中心A")
    assert ca.depth == 1
    a1 = _by_name(roots, "部门A1")
    assert a1.depth == 2
    # 父子层级：部门A1 是 中心A 的 child（缩进 +2 空格 = depth+1）
    assert a1 in ca.children
    assert ca in root.children


# ── AC2 名称 / 标注拆分（含空标注）──
def test_parse_name_annotation_split():
    roots = mg.parse_indent_tree(DEEP)
    a2 = _by_name(roots, "部门A2")
    assert a2.name == "部门A2"
    assert a2.annotation == "张三"
    a1 = _by_name(roots, "部门A1")
    assert a1.name == "部门A1"
    # 无 [标注] → annotation 为空（空串或 None 视实现，统一断言 falsy 且非含括号）
    assert not a1.annotation
    cb = _by_name(roots, "中心B")
    assert cb.annotation == "李四"


# ── AC3 冒号结尾节点带逐行缩进子节点 ──
def test_parse_colon_children():
    roots = mg.parse_indent_tree(DEEP)
    root = roots[0]
    # 集团: 有 2 个子（中心A / 中心B）
    assert [c.name for c in root.children] == ["中心A", "中心B"]
    ca = _by_name(roots, "中心A")
    assert [c.name for c in ca.children] == ["部门A1", "部门A2"]


# ── AC4 合并行展开为多叶子，各带 annotation ──
def test_parse_inline_leaf_list():
    roots = mg.parse_indent_tree(SAMPLE)
    root = roots[0]
    assert root.name == "示例公司"
    assert root.annotation == "汇总"
    marketing = _by_name(roots, "营销中心")
    assert marketing.annotation == "利润"
    # 合并行 [华东区 [利润], 华南区 [利润]] → 2 叶子
    leaf_names = [c.name for c in marketing.children]
    assert leaf_names == ["华东区", "华南区"]
    for leaf in marketing.children:
        assert leaf.annotation == "利润"
        assert leaf.children == []  # 叶子无子
    # 平级 研发中心 / 财务部 是 root 的子（非营销中心的子）
    assert [c.name for c in root.children] == ["营销中心", "研发中心", "财务部"]
    assert _by_name(roots, "研发中心").annotation == "成本"
    assert _by_name(roots, "财务部").annotation == "费用"
