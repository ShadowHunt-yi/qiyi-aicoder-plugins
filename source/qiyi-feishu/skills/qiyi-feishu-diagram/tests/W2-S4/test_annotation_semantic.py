"""W2-S4 标注语义映射单测（负责人 / 责任中心类型 · §1.6.4 显示文字）。

AC1 行政语义：标注=负责人，text=名称\\n负责人
AC2 预算语义：标注=责任中心类型，驱动 W2-S3 配色分类
AC3 无标注节点 text 仅名称（无多余换行）
"""
import mindmap_gen as mg


def _node(name, annotation=""):
    return mg.TreeNode(name=name, annotation=annotation)


def _text_of(nodes, name):
    for nd in nodes:
        if nd["text"]["text"].split("\n")[0] == name:
            return nd["text"]["text"]
    raise KeyError(name)


# ── AC1 行政标注=负责人，text=名称\n负责人 ──
def test_annotation_admin_owner_text():
    n = _node("营销中心", annotation="张三")
    # 行政语义函数原样返回负责人作显示尾段
    assert mg.admin_annotation(n) == "张三"
    # 经 build 组装：text = 名称\n负责人
    roots = [_node("ROOT")]
    child = _node("营销中心", annotation="张三")
    child.parent = roots[0]
    child.depth = 1
    roots[0].children.append(child)
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    assert _text_of(nodes, "营销中心") == "营销中心\n张三"


# ── AC2 预算标注=责任中心类型·驱动配色分类 ──
def test_annotation_budget_drives_color():
    # 预算标注语义（round2 真实标注词）：把标注解释为责任中心类型（显示文字用原标注）
    n = _node("营销中心", annotation="经营性")
    assert mg.budget_annotation(n) == "经营性"
    # 同一标注驱动配色：经营性 → 极光绿
    assert mg.budget_color(n, 1) == ("#F6FFED", "#52C41A")
    # 成本中心 → 拂晓蓝
    m = _node("研发中心", annotation="成本中心")
    assert mg.budget_color(m, 1) == ("#E6F7FF", "#1890FF")
    # build 流水线：预算图用 budget_color + budget_annotation，配色与文字一致
    roots = [_node("示例公司", annotation="预算维度")]
    c = _node("营销中心", annotation="经营性")
    c.parent = roots[0]; c.depth = 1
    roots[0].children.append(c)
    nodes = mg.build_mindmap(roots, color_strategy=mg.budget_color, annot_semantic=mg.budget_annotation)
    # 营销中心 fill 命中经营性绿
    for nd in nodes:
        if nd["text"]["text"].startswith("营销中心"):
            assert nd["style"]["fill_color"] == "#F6FFED"
            assert nd["style"]["border_color"] == "#52C41A"
            assert nd["text"]["text"] == "营销中心\n经营性"


# ── AC3 无标注节点 text 仅名称（无多余换行）──
def test_annotation_empty_text_name_only():
    n = _node("纯部门")  # 无标注
    assert mg.admin_annotation(n) == ""
    assert mg.budget_annotation(n) == ""
    roots = [_node("ROOT")]
    c = _node("纯部门")  # 空标注
    c.parent = roots[0]; c.depth = 1
    roots[0].children.append(c)
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    txt = _text_of(nodes, "纯部门")
    assert txt == "纯部门"
    assert "\n" not in txt  # 无多余换行
