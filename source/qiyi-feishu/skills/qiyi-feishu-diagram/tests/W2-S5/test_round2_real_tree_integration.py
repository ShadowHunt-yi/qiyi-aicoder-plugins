"""W2 round 2 真集成对账 + 根治补测（RFC §1.6.3 round2）。

真集成揪出的 gap：预算配色映射键（利润/成本/费用）≠ 真实标注词
（成本中心/经营性/区域/预算维度）→ 全部静默归灰。round 2 改两级映射：
  真实标注词 → 责任中心类型 → 色。

本文件用本地 golden fixture（admin/budget tree.txt + json）跑生成器对账：
  ADV-1 admin 6 维全等 golden（119 / 4 档蓝 / 左右贪心 59/59）
  ADV-1 budget 配色对账 golden（成本中心蓝 / 经营性·区域绿 / 根金 / 71 节点）
        左右按贪心最优断言（35/35），不强求复现 golden 的历史非最优 36/34
  ADV-2 未知标注 → raise ValueError（不静默归灰·根治）
  EC2   布局阈值 50/51 边界显式断言
  EC1/EC4 标注健壮性（逗号叶子 / tab·奇数空格缩进）
"""
import collections
import json
from pathlib import Path

import pytest

import mindmap_gen as mg

_GOLDEN = Path(
    "/Users/frankzhoulin/dev/qiyi-aicoder-plugins/source/qiyi-feishu/dev/W2/golden"
)


def _load(name):
    txt = (_GOLDEN / f"{name}.tree.txt").read_text(encoding="utf-8")
    gold = json.loads((_GOLDEN / f"{name}.json").read_text(encoding="utf-8"))
    return txt, gold


def _norm(c):
    return c.lower() if isinstance(c, str) else c


def _pipeline(text, color, annot):
    roots = mg.parse_indent_tree(text)
    nodes = mg.build_mindmap(roots, color_strategy=color, annot_semantic=annot)
    payload = mg.to_create_board_nodes_payload(nodes)
    return roots, nodes, payload


# ─────────────── ADV-1 admin 真实树 6 维全等 golden ───────────────
def test_real_admin_six_dim_equals_golden():
    txt, gold = _load("admin")
    roots, nodes, payload = _pipeline(txt, mg.admin_color, mg.admin_annotation)

    # 维1 节点总数 == golden（119）
    assert len(payload) == len(gold) == 119

    # 维4 配色分布按 depth 4 档蓝 == golden 分布
    gold_fills = collections.Counter(
        (_norm(n["fill_color"]), _norm(n["border_color"])) for n in gold
    )
    out_fills = collections.Counter(
        (_norm(n["style"]["fill_color"]), _norm(n["style"]["border_color"]))
        for n in payload
    )
    assert out_fills == gold_fills

    # 维5 左右贪心均衡 59/59（一级子树规模和）
    root = roots[0]
    sizes = mg.compute_subtree_sizes(root)
    fl = root.children
    li, ri, ls, rs = mg.greedy_partition([sizes[c] for c in fl])
    assert (ls, rs) == (59, 59)
    root_node = next(n for n in payload if n["mind_map"]["parent_id"] == "")
    assert root_node["mind_map_root"]["layout"] == "left_right"

    # 维3 层级深度分布 == golden
    gold_depth = collections.Counter(n["depth"] for n in gold)
    assert dict(sorted(gold_depth.items())) == {0: 1, 1: 12, 2: 37, 3: 69}


# ─────────────── ADV-1 budget 真实树配色对账 golden ───────────────
def test_real_budget_color_reconcile_golden():
    txt, gold = _load("budget")
    roots, nodes, payload = _pipeline(txt, mg.budget_color, mg.budget_annotation)

    # 维1 节点总数 == golden（71）
    assert len(payload) == len(gold) == 71

    # 配色分布对账 golden（成本中心蓝43 + 经营性·区域绿27 + 根金1）
    gold_fills = collections.Counter(
        (_norm(n["fill_color"]), _norm(n["border_color"])) for n in gold
    )
    out_fills = collections.Counter(
        (_norm(n["style"]["fill_color"]), _norm(n["style"]["border_color"]))
        for n in payload
    )
    assert out_fills == gold_fills, f"\n out={out_fills}\n gold={gold_fills}"

    # 逐一级节点对账：成本中心→蓝 / 经营性·区域→绿 / 根→金
    by_text = {}
    for nd in payload:
        head = nd["text"]["text"].split("\n")[0]
        by_text[head] = (
            _norm(nd["style"]["fill_color"]),
            _norm(nd["style"]["border_color"]),
        )
    blue = ("#e6f7ff", "#1890ff")
    green = ("#f6ffed", "#52c41a")
    gold_color = ("#ffe7a8", "#faad14")
    assert by_text["客服中心"] == blue       # 成本中心
    assert by_text["财务中心"] == blue       # 成本中心
    assert by_text["大住宿BU"] == green      # 经营性
    assert by_text["大交通BU"] == green      # 经营性
    assert by_text["海外区"] == green        # 区域
    assert by_text["中国区"] == green        # 区域
    assert by_text["示例公司"] == gold_color  # 根

    # 左右按贪心最优断言（35/35，不强求复现 golden 历史 36/34）
    root = roots[0]
    sizes = mg.compute_subtree_sizes(root)
    fl = root.children
    li, ri, ls, rs = mg.greedy_partition([sizes[c] for c in fl])
    assert (ls, rs) == (35, 35)


# ─────────────── ADV-2 未知标注 → raise（不静默归灰·根治）───────────────
def test_unknown_annotation_raises_not_silent_grey():
    text = "示例公司 [预算维度]:\n  神秘部门 [未知中心]"
    roots = mg.parse_indent_tree(text)
    with pytest.raises(ValueError) as ei:
        mg.build_mindmap(
            roots,
            color_strategy=mg.budget_color,
            annot_semantic=mg.budget_annotation,
        )
    msg = str(ei.value)
    assert "未知中心" in msg, "告警须带未知标注值便于定位"
    assert "映射" in msg or "登记" in msg, "告警须提示登记到映射表"


def test_known_real_annotations_do_not_raise():
    # round2 后真实标注词全部可识别·不再 raise
    for annot in ("成本中心", "经营性", "区域"):
        n = mg.TreeNode(name="X", annotation=annot)
        f, b = mg.budget_color(n, 1)
        assert f.startswith("#")


# ─────────────── EC2 布局阈值 50/51 边界 ───────────────
def _exact_n_tree(n):
    # 1 根 + (n-1) 一级叶子 = 恰 n 节点
    lines = ["根 [预算维度]:"]
    for i in range(n - 1):
        lines.append(f"  叶{i} [成本中心]")
    return "\n".join(lines)


def test_layout_threshold_50_is_up_down():
    text = _exact_n_tree(50)
    roots = mg.parse_indent_tree(text)
    assert mg.count_nodes(roots) == 50
    nodes = mg.build_mindmap(roots, mg.budget_color, mg.budget_annotation)
    root = next(n for n in nodes if n["mind_map"]["parent_id"] == "")
    assert root["mind_map_root"]["layout"] == "up_down"


def test_layout_threshold_51_is_left_right():
    text = _exact_n_tree(51)
    roots = mg.parse_indent_tree(text)
    assert mg.count_nodes(roots) == 51
    nodes = mg.build_mindmap(roots, mg.budget_color, mg.budget_annotation)
    root = next(n for n in nodes if n["mind_map"]["parent_id"] == "")
    assert root["mind_map_root"]["layout"] == "left_right"


# ─────────────── EC1 合并行标注含逗号 / EC4 tab·奇数空格 健壮性 ───────────────
def test_ec1_inline_leaves_with_annotation_comma():
    # 合并行右侧叶子各带标注·逗号分隔须正确拆分且保标注
    text = "根 [预算维度]: [客服 [成本中心], 大住宿BU [经营性], 海外区 [区域]]"
    roots = mg.parse_indent_tree(text)
    leaves = roots[0].children
    assert [l.name for l in leaves] == ["客服", "大住宿BU", "海外区"]
    assert [l.annotation for l in leaves] == ["成本中心", "经营性", "区域"]


def test_ec4_tab_and_odd_space_indent_robust():
    # tab 缩进 + 奇数空格不应吞节点（至少不崩 + 保留全部名称）
    text = "根 [预算维度]:\n   客服中心 [成本中心]\n\t财务中心 [成本中心]"
    roots = mg.parse_indent_tree(text)
    # 收集所有 name
    names = []

    def walk(n):
        names.append(n.name)
        for c in n.children:
            walk(c)

    for r in roots:
        walk(r)
    assert "客服中心" in names and "财务中心" in names and "根" in names
