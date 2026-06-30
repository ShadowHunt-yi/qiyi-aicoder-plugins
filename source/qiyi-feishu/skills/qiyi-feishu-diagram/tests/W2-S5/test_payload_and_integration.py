"""W2-S5 create_board_nodes 封装 + 集成对账（§1.6.5 防坑 2 / §1.6.6 6 维等价）。

AC1 创建前过滤掉全部只读字段（z_index/*_color_type/border_opacity/theme_*/x/y/width/height）
AC2 不生成 connector 节点（思维导图自带连线）
AC3/AC4 黄金样本逐节点等价 —— 真飞书白板对账归 Orchestrator 阶段5（本 agent 无 MCP）；
        此处用构造的代表性中等规模树（>50 节点）跑完整流水线·断言输出 JSON 6 维语义自洽，
        作 mock 集成（替代真黄金白板·TDD 数据纪律）。
"""
import mindmap_gen as mg

READONLY = {
    "z_index", "fill_color_type", "border_color_type", "border_opacity",
    "theme_id", "theme_type", "width", "height",
}

# 构造中等规模缩进树（>50 节点）作 mock 黄金样本：
# 1 根 + 12 一级·每个一级 4 叶子 = 1 + 12*5 = 61 节点
def _build_medium_admin_tree():
    lines = ["集团 [总裁]:"]
    for i in range(12):
        leaves = ", ".join(f"叶{i}_{j} [责{i}{j}]" for j in range(4))
        lines.append(f"  中心{i} [负责人{i}]: [{leaves}]")
    text = "\n".join(lines)
    return text


def _pipeline(text, color, annot):
    roots = mg.parse_indent_tree(text)
    nodes = mg.build_mindmap(roots, color_strategy=color, annot_semantic=annot)
    payload = mg.to_create_board_nodes_payload(nodes)
    return roots, nodes, payload


# ── AC1 过滤只读字段 ──
def test_filter_readonly_fields():
    text = _build_medium_admin_tree()
    _, nodes, payload = _pipeline(text, mg.admin_color, mg.admin_annotation)
    # 人为往 build 输出注入只读字段·模拟 get_board_nodes 读回带的脏字段
    for nd in nodes:
        nd["z_index"] = 99
        nd["fill_color_type"] = "x"
        nd["border_color_type"] = "y"
        nd["border_opacity"] = 50
        nd["theme_id"] = "t"
        nd["theme_type"] = "tt"
        nd["width"] = 120
        nd["height"] = 40
        nd["style"]["fill_color_type"] = "z"
    cleaned = mg.to_create_board_nodes_payload(nodes)
    for nd in cleaned:
        for k in READONLY:
            assert k not in nd, f"顶层残留只读字段 {k}"
            assert k not in nd.get("style", {}), f"style 残留只读字段 {k}"
        # x/y 必须保留为 0（交飞书自动布局·非"算出的 x/y"·INV9）
        assert nd["x"] == 0 and nd["y"] == 0


# ── AC2 不建 connector ──
def test_no_connector_created():
    text = _build_medium_admin_tree()
    _, _, payload = _pipeline(text, mg.admin_color, mg.admin_annotation)
    for nd in payload:
        assert nd["type"] == "mind_map", "只应有 mind_map 节点·思维导图自带连线不建 connector"
    # 封装不调任何 MCP/飞书 API：to_create_board_nodes_payload 仅产 JSON 数组（纯函数）
    assert isinstance(payload, list)


# ── AC3 mock 黄金等价（行政·6 维自洽）──
def test_golden_admin_node_equivalence():
    text = _build_medium_admin_tree()
    roots, nodes, payload = _pipeline(text, mg.admin_color, mg.admin_annotation)
    # 维1 节点总数 = 61（>50）
    assert len(payload) == 61
    root = roots[0]
    assert mg.count_nodes(roots) == 61
    idx = {nd["id"]: nd for nd in payload}
    root_node = next(n for n in payload if n["mind_map"]["parent_id"] == "")
    # 维5 左右分侧：12 一级均分 6/6（贪心·各一级子树规模相等=5）
    lc = root_node["mind_map_root"]["left_children"]
    rc = root_node["mind_map_root"]["right_children"]
    assert len(lc) == 6 and len(rc) == 6
    assert root_node["mind_map_root"]["layout"] == "left_right"
    # 维2 父子关系：每子 parent_id 指向存在的父
    for nd in payload:
        pid = nd["mind_map"]["parent_id"]
        if pid:
            assert pid in idx
    # 维4 配色：根 depth0 命中行政档3 / 一级档2
    assert root_node["style"]["fill_color"] == "#91D5FF"
    l1 = idx[lc[0]]
    assert l1["style"]["fill_color"] == "#BAE7FF"
    assert l1["mind_map_node"]["layout_position"] == "left"
    # 维6 显示文字：名称\n负责人
    assert root_node["text"]["text"] == "集团\n总裁"
    assert l1["text"]["text"].startswith("中心") and "\n负责人" in l1["text"]["text"]
    # 维3 层级：叶子 parent 是一级·一级 parent 是根
    leaf = next(n for n in payload if n["text"]["text"].startswith("叶"))
    leaf_parent = idx[leaf["mind_map"]["parent_id"]]
    assert leaf_parent["text"]["text"].startswith("中心")
    assert "layout_position" not in leaf["mind_map_node"]  # 二级不写 layout_position


# ── AC4 mock 黄金等价（预算·责任中心 5 色 + ≤50 走 up_down）──
def test_golden_budget_node_equivalence():
    # 预算 mock（round2 真实标注词）：1 根 + 6 一级·每个 3 叶子 = 1+6*4=25 ≤50 → up_down
    centers = ["经营性", "成本中心", "区域", "经营性", "成本中心", "区域"]
    lines = ["示例公司 [预算维度]:"]
    for i, c in enumerate(centers):
        leaves = ", ".join(f"单元{i}_{j} [{c}]" for j in range(3))
        lines.append(f"  组织{i} [{c}]: [{leaves}]")
    text = "\n".join(lines)
    roots, nodes, payload = _pipeline(text, mg.budget_color, mg.budget_annotation)
    assert len(payload) == 25
    root_node = next(n for n in payload if n["mind_map"]["parent_id"] == "")
    # ≤50 → up_down
    assert root_node["mind_map_root"]["layout"] == "up_down"
    # 根金盏黄
    assert root_node["style"]["fill_color"] == "#FFE7A8"
    assert root_node["style"]["border_color"] == "#FAAD14"
    idx = {nd["id"]: nd for nd in payload}
    # 责任中心配色命中（经营性·区域→绿 / 成本中心→蓝）
    expect = {"经营性": ("#F6FFED", "#52C41A"), "区域": ("#F6FFED", "#52C41A"), "成本中心": ("#E6F7FF", "#1890FF")}
    for nd in payload:
        t = nd["text"]["text"]
        for ctr, (f, b) in expect.items():
            if t.endswith("\n" + ctr) and t.startswith("组织"):
                assert nd["style"]["fill_color"] == f
                assert nd["style"]["border_color"] == b
    # 文字组装：text=名称\n责任中心类型（标注词原样作尾段）
    org0 = next(n for n in payload if n["text"]["text"].startswith("组织0"))
    assert org0["text"]["text"] == "组织0\n经营性"
